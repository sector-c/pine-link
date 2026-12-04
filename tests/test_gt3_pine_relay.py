"""GT3 USA 1.10 PINE relay (no compiled helper): offline checks on a fake EE."""
import copy
import json
import struct
import threading
import time
import unittest
from pathlib import Path

from engines.gt3_pine_relay import (ENGINE, IDENTITY, MEMORY, PACKET, SIGNATURES, REPLY_SIZE_SITES,
                                    REPLY_SIZE_ORIGINAL, REPLY_SIZE_ONE_SLOT, GT3PineRelay,
                                    GT3SessionUncertain, load_profile, status_block)
from hub.legacy_auto import RETAIL_ENGINES
from protocol_registry import load, scan

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / 'protocols' / 'gt3.u.110.protocol'
M = MEMORY
Q, POOL = M['message_queues'], M['message_pool']
FRAME = PACKET['frame_bytes']


class EE:
    """Word-addressed fake PINE endpoint speaking the real P/W wire format."""

    def __init__(self, endpoint, pool=True):
        self.endpoint = endpoint
        self.identity, self.status = IDENTITY, 0
        self.mem = {a: w for a, w in SIGNATURES}
        self.mem[M['wait_thread']] = 0xFFFFFFFF
        self.fail_writes = False
        if pool:
            self.init_pool()

    def init_pool(self):
        nodes = [POOL + 16 * i for i in range(PACKET['pool_nodes'])]
        self.mem[Q] = nodes[0]
        self.mem[Q + 4] = nodes[-1] + 8
        for i, n in enumerate(nodes):
            self.mem[n + 8] = nodes[i + 1] if i + 1 < len(nodes) else 0
            self.mem[n + 12] = Q if i == 0 else nodes[i - 1] + 8
        for c in range(8):
            self.mem[Q + 8 + 8 * c] = 0
            self.mem[Q + 12 + 8 * c] = Q + 8 + 8 * c

    def info(self):
        return self.identity, self.status

    def call(self, raw):
        out, i = b'', 0
        while i < len(raw):
            if raw[i] == 2:
                out += struct.pack('<I', self.mem.get(struct.unpack_from('<I', raw, i + 1)[0], 0)); i += 5
            elif raw[i] == 6:
                if self.fail_writes:
                    raise ConnectionError('emulator closed')
                a, v = struct.unpack_from('<II', raw, i + 1); self.mem[a] = v; i += 9
            else:
                raise AssertionError('unexpected PINE opcode')
        return out

    def block(self, a, n):
        return b''.join(struct.pack('<I', self.mem.get(x, 0)) for x in range(a, a + n, 4))

    def write_words(self, entries):
        for a, v in entries:
            if self.fail_writes:
                raise ConnectionError('emulator closed')
            self.mem[a] = v

    # game-side helpers
    def send(self, msg):
        """pdi1394_send_msg: take the free-list head (the relay sees the pop)."""
        head = self.mem[Q]
        self.mem[head], self.mem[head + 4] = struct.unpack('<II', msg)
        nxt = self.mem[head + 8]
        self.mem[Q] = nxt
        if nxt:
            self.mem[nxt + 12] = Q
        else:
            self.mem[Q + 4] = Q

    def channel(self, c=1):
        seq, a = [], self.mem[Q + 8 + 8 * c]
        while a:
            seq.append(struct.pack('<II', self.mem[a], self.mem[a + 4])); a = self.mem[a + 8]
        return seq


class ProfileTests(unittest.TestCase):
    def test_shipped_profile_loads_as_auto_pair(self):
        p = load(PROFILE)
        self.assertEqual((p.engine, p.identity, p.nodes), (ENGINE, IDENTITY, 2))
        self.assertEqual(p.capabilities.attachment, 'legacy-auto-pair')
        self.assertIn(IDENTITY, scan(ROOT / 'protocols').entries)
        self.assertIs(RETAIL_ENGINES[ENGINE], GT3PineRelay)

    def test_tampered_profile_is_rejected(self):
        raw = json.loads(PROFILE.read_text())
        for change in (('memory', 'frame_buffer', '0x00100000'),
                       ('signatures', 0, {'address': '0x0026E9FC', 'word': '0x00000000'}),
                       ('revision', 'crc', '00000000'), ('nodes', None, 3), ('engine', None, 'gt3-managed-v1')):
            d = copy.deepcopy(raw)
            if change[1] is None:
                d[change[0]] = change[2]
            else:
                d[change[0]][change[1]] = change[2]
            with self.subTest(change=change), self.assertRaises(ValueError):
                load_profile(PROFILE, d)

    def test_status_block_puts_own_guid_first(self):
        a, b = status_block(0), status_block(1)
        self.assertEqual(len(a), PACKET['status_bytes'])
        self.assertEqual((a[:8], a[8:16]), (b[8:16], b[:8]))
        self.assertEqual(struct.unpack_from('<iii', a, 0x40), (2, 3, 0))


class ReadyAndGuardTests(unittest.TestCase):
    def test_not_ready_before_pool_init_and_ready_after(self):
        a, b = EE('a', pool=False), EE('b')
        r = GT3PineRelay(load(PROFILE))
        self.assertFalse(r.ready(a, b))
        a.init_pool()
        before = dict(a.mem)
        self.assertTrue(r.ready(a, b))
        self.assertEqual(a.mem, before)                  # readiness never writes

    def test_modified_call_site_or_other_game_is_refused(self):
        a, b = EE('a'), EE('b')
        a.mem[REPLY_SIZE_SITES[2]] = REPLY_SIZE_ONE_SLOT   # left behind by someone else
        with self.assertRaises(RuntimeError):
            GT3PineRelay().ready(a, b)
        a, b = EE('a'), EE('b')
        b.identity = ('slus-20645', '7290669c', '1.00')
        with self.assertRaises(RuntimeError):
            GT3PineRelay().ready(a, b)

    def test_same_endpoint_twice_is_refused(self):
        a = EE('7651')
        with self.assertRaises(RuntimeError):
            GT3PineRelay().ready(a, EE('7651'))


class MessageTests(unittest.TestCase):
    def test_lobby_message_reaches_peer_channel_and_wakes_waiter(self):
        a, b = EE('a'), EE('b')
        r = GT3PineRelay(load(PROFILE))
        previous, pending = [None, None], [[], []]
        r.collect_sends((a, b), previous, pending)       # first look
        a.send(bytes.fromhex('1122334455667788'))
        r.collect_sends((a, b), previous, pending)
        self.assertEqual(pending, [[], [bytes.fromhex('1122334455667788')]])
        b.mem[M['wait_thread']] = 7
        r.flush((a, b), pending, threading.Event())
        self.assertEqual(b.channel(), [bytes.fromhex('1122334455667788')])
        self.assertEqual(b.mem[Q + 0x48 + 4], 1)
        self.assertEqual(b.mem[M['vblank_timeout']], 180)
        qs = r.queues(b)
        self.assertEqual(qs.accounted(), PACKET['pool_nodes'])   # node moved, not created

    def test_identical_key_state_is_queued_once(self):
        a, b = EE('a'), EE('b')
        r = GT3PineRelay()
        previous, pending = [None, None], [[], []]
        r.collect_sends((a, b), previous, pending)
        key = bytes.fromhex('4000000000000001')
        a.send(key); a.send(key)
        r.collect_sends((a, b), previous, pending)
        self.assertEqual(pending[1], [key])


class RaceTests(unittest.TestCase):
    def in_race(self, *ees):
        for ee in ees:
            ee.mem[M['race_enabled']] = 1
            ee.mem[M['link_go']] = 0

    def test_race_copies_frames_forwards_end_and_restores_patch(self):
        a, b = EE('a'), EE('b')
        self.in_race(a, b)
        for o in range(0, FRAME, 4):
            a.mem[M['frame_buffer'] + o] = 0xA0000000 + o
            b.mem[M['frame_buffer'] + o] = 0xB0000000 + o
        r = GT3PineRelay(load(PROFILE))
        seen = []

        def quit_later():
            time.sleep(.05)
            self.assertEqual([a.mem[s] for s in REPLY_SIZE_SITES], [REPLY_SIZE_ONE_SLOT] * 4)
            # console a quits: END in its own frame, then it leaves the race
            last = M['frame_buffer'] + 0x78
            a.mem[last] = (a.mem[last] & 0x00FFFFFF) | 0x80000000
            time.sleep(.02)
            a.mem[M['race_enabled']] = 0
            time.sleep(.05)
            seen.append(b.mem[M['frame_buffer'] + FRAME + 0x78] >> 24)
            b.mem[M['race_enabled']] = 0

        t = threading.Thread(target=quit_later); t.start()
        r.race((a, b), threading.Event(), time.monotonic() + 5)
        t.join()
        self.assertEqual(seen, [0x80])                  # peer got END after the quitter left
        self.assertEqual(b.mem[M['frame_buffer'] + FRAME], 0xA0000000)
        self.assertEqual(a.mem[M['frame_buffer'] + FRAME], 0xB0000000)
        for ee in (a, b):
            self.assertEqual([ee.mem[s] for s in REPLY_SIZE_SITES], [REPLY_SIZE_ORIGINAL] * 4)
        self.assertEqual(r.patched, [])

    def test_restore_failure_is_uncertain_and_run_reports_it(self):
        a, b = EE('a'), EE('b')
        self.in_race(a, b)
        r = GT3PineRelay(load(PROFILE))
        stop = threading.Event()

        def close_b():
            time.sleep(.05)
            b.fail_writes = True
            stop.set()

        threading.Thread(target=close_b).start()
        with self.assertRaises(GT3SessionUncertain):
            r.run(a, b, stop, time.monotonic() + 5)
        self.assertEqual(r.restoration, 'unconfirmed')
        self.assertEqual([a.mem[s] for s in REPLY_SIZE_SITES], [REPLY_SIZE_ORIGINAL] * 4)

    def test_clean_stop_in_lobby_confirms_restoration(self):
        a, b = EE('a'), EE('b')
        r = GT3PineRelay(load(PROFILE))
        stop = threading.Event()
        threading.Timer(.05, stop.set).start()
        r.run(a, b, stop, time.monotonic() + 5)
        self.assertEqual(r.restoration, 'confirmed')
        self.assertEqual(a.block(M['bus_status'], PACKET['status_bytes']), status_block(0))
        self.assertEqual(b.block(M['bus_status'], PACKET['status_bytes']), status_block(1))
        self.assertEqual(a.mem[M['reset_nodes']], 2)


if __name__ == '__main__':
    unittest.main()
