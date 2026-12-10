"""Attach flow (research.native_attach): hook Cobra while it boots, no pause.

Offline: a model PINE client with word memory. The real original routine is
not in the repository, so its pinned hash is pointed at a stand-in.
"""
import hashlib
import struct
import unittest
from unittest import mock

from arcade_profiles import EX, JP
from research import cobra_runtime_trial as T
from research import native_attach as N
from research.cobra_native_windows import compiled

FAKE = bytes(range(256))*2+bytes(112)       # 624 bytes standing in for the original
CTX = T.A+0xc73080+EX.data_delta             # first tx context word (EX)


class Client:
    def __init__(self):
        self.mem = {}; self.serial = 'nm00021'; self.status = 0; self.writes = 0
    def info(self): return ((self.serial, '00000000', ''), self.status)
    def words(self, addresses): return tuple(self.mem.get(a, 0) for a in addresses)
    def block(self, a, n): return b''.join(struct.pack('<I', self.mem.get(a+i, 0)) for i in range(0, n, 4))
    def write_words(self, entries):
        self.writes += 1
        for a, w in entries: self.mem[a] = w
    def connection_snapshot(self): return (1, 4242)
    def pin_connection(self, epoch): pass
    def connection_is_pinned(self, epoch): return True
    def close(self): pass
    def load(self, profile=EX):
        for a, w in profile.signatures: self.mem[T.A+a] = w
        for i, (w,) in enumerate(struct.iter_unpack('<I', FAKE)): self.mem[N.START[profile.id]+4*i] = w
    def reset(self): self.mem.clear()


class AttachTests(unittest.TestCase):
    def setUp(self):
        digest = hashlib.sha256(FAKE).hexdigest()
        self.enterContext(mock.patch.dict(T.ORIGINAL, {EX.id: digest, JP.id: digest}))
        self.said = []; self.client = Client()
        self.slot = N.Slot('28011', 0, self.said.append, None)
        self.slot.listening = lambda: True
        self.enterContext(mock.patch.object(N, 'Pine', lambda *a, **k: self.client))

    def step(self, clock=lambda: 0.0):
        return self.slot.step(lambda profile: compiled(profile), clock=clock)

    def messages(self): return [m for m in self.said if isinstance(m, str)]

    def test_boot_then_hook_without_pausing(self):
        self.client.serial = ''
        self.step(); self.assertIn('WAITING FOR GAME', self.messages()[-1])
        self.client.serial = 'nm00021'
        self.assertEqual(self.step(), N.FAST); self.assertIn('COBRA BOOTING', self.messages()[-1])
        self.client.load(); self.step()
        self.assertEqual(self.slot.state, 'hooked')
        self.assertIn('PINE.LINK CONNECTED (PLAYER 1, COBRA EX)', self.messages()[-1])
        image = self.slot.peer.image
        self.assertEqual(self.client.block(N.START[EX.id], len(image)), image)
        self.assertEqual(self.client.words((T.RING+0x10,)), (struct.unpack_from('<I', self.slot.peer.ring, 0x10)[0],))
        self.assertEqual(self.client.status, 0)

    def test_late_start_is_code_1_until_hard_reset(self):
        self.client.load(); self.client.mem[CTX] = 1
        self.step()
        self.assertEqual(self.slot.state, 'failed')
        self.assertEqual(self.messages()[-1], 'PORT 28011: PINE.LINK CONNECT FAILED. CLOSE AND RESTART GAME TO TRY AGAIN. (CODE 1)')
        self.assertEqual(self.client.writes, 0)
        self.step(); self.assertEqual(self.slot.state, 'failed')   # still the old boot
        self.client.reset(); self.step(); self.assertEqual(self.slot.state, 'booting')
        self.client.load(); self.step(); self.assertEqual(self.slot.state, 'hooked')

    def test_unexpected_code_is_code_2_after_grace(self):
        self.client.load(); self.client.mem[N.START[EX.id]] ^= 1
        self.assertEqual(self.step(lambda: 0.0), N.FAST); self.assertNotEqual(self.slot.state, 'failed')
        self.step(lambda: N.LOAD_GRACE+1)
        self.assertTrue(self.messages()[-1].endswith('(CODE 2)'))

    def test_ring_area_in_use_is_code_3(self):
        self.client.load(); self.client.mem[T.RING+0x2000] = 7
        self.step(); self.assertTrue(self.messages()[-1].endswith('(CODE 3)'))
        self.assertNotEqual(self.client.block(N.START[EX.id], 624)[:16], self.slot.peer.image[:16] if self.slot.peer else b'')

    def test_other_games_left_alone(self):
        self.client.serial = 'nm00032'; self.step()
        self.assertEqual(self.messages()[-1], 'PORT 28011: UNSUPPORTED GAME OR VERSION.')
        self.assertEqual(self.client.writes, 0)

    def test_mixed_revision_refused_before_writes(self):
        self.client.load(JP)
        self.slot.step(lambda profile: compiled(profile), expected=EX)
        self.assertIn('DIFFERENT COBRA REVISION', self.messages()[-1])
        self.assertEqual(self.client.writes, 0)

    def test_network_started_during_ring_install_never_replaces_rpc(self):
        self.client.load()
        write = self.client.write_words
        def advance(entries):
            write(entries)
            self.client.mem[CTX] = 1
        self.client.write_words = advance
        self.step()
        self.assertEqual(self.slot.state, 'failed')
        self.assertTrue(self.messages()[-1].endswith('(CODE 1)'))
        self.assertEqual(self.client.block(N.START[EX.id], 624), FAKE)

    def test_uncertain_write_refuses_retry(self):
        self.client.load()
        def broken(entries):
            raise OSError('simulated lost write response')
        self.client.write_words = broken
        self.step()
        self.assertEqual(self.slot.state, 'failed')
        self.assertTrue(self.messages()[-1].endswith('(CODE 2)'))
        self.step()
        self.assertEqual(self.slot.state, 'failed')

    def test_jp_detected(self):
        self.client.load(JP); self.step()
        self.assertIn('COBRA JP', self.messages()[-1])


if __name__ == '__main__':
    unittest.main()
