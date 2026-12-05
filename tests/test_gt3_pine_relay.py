"""GT3 USA 1.10 PINE relay (no compiled helper): offline checks on a fake EE."""
import copy
import json
import struct
import threading
import time
import unittest
from pathlib import Path

import engines.gt3_pine_relay as relay_module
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

    def give_back(self, node):
        """A consumed message node pushed back at the free-list head."""
        head = self.mem[Q]
        self.mem[node + 8], self.mem[node + 12] = head, Q
        if head:
            self.mem[head + 12] = node + 8
        else:
            self.mem[Q + 4] = node + 8
        self.mem[Q] = node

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

    def test_node_returned_to_the_head_does_not_flood_the_peer(self):
        a, b = EE('a'), EE('b')
        r = GT3PineRelay()
        previous, pending = [None, None], [[], []]
        r.collect_sends((a, b), previous, pending)       # first look
        first = a.mem[Q]
        a.send(bytes.fromhex('1100000000000001'))
        a.send(bytes.fromhex('1200000000000002'))
        a.give_back(first)                               # consumed elsewhere, back at the head
        r.collect_sends((a, b), previous, pending)
        self.assertEqual(pending[1], [bytes.fromhex('1100000000000001'), bytes.fromhex('1200000000000002')])
        self.assertEqual(pending[0], [])

    def test_node_taken_for_a_delivery_is_not_a_send(self):
        a, b = EE('a'), EE('b')
        r = GT3PineRelay()
        previous, pending = [None, None], [[], []]
        r.collect_sends((a, b), previous, pending)
        a.send(bytes.fromhex('1100000000000001'))
        r.collect_sends((a, b), previous, pending)
        r.flush((a, b), pending, threading.Event())     # b's middle node now carries it
        b.send(bytes.fromhex('2200000000000002'))
        r.collect_sends((a, b), previous, pending)
        self.assertEqual(pending, [[bytes.fromhex('2200000000000002')], []])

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
        self.addCleanup(setattr, relay_module, 'LOCKSTEP', relay_module.LOCKSTEP)
        relay_module.LOCKSTEP = False                   # the free-copy fallback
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
            a.mem[M['link_go']] = 0xFFFFFFFF            # a's session ends
            time.sleep(.05)
            seen.append(b.mem[M['frame_buffer'] + FRAME + 0x78] >> 24)
            b.mem[M['link_go']] = 0xFFFFFFFF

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


class Console(threading.Thread):
    """A fake GT3 race on a fake EE, as T473 / T475 / T480 run it.

    Every drawn frame: IEEE1394Port::send returns 0 while g_linkEnabled is 0;
    otherwise, once the link thread's exchange is done (F_0022D0F0), the frame
    set is taken and the race steps on it; the thread then runs the next
    exchange at once: the stock IOP loops our own frame back into slot 0, then
    g_linkSeq += 1. The input this console sends with exchange S is
    marker(node, S), and each step records what it used for both nodes."""

    def __init__(self, ee, node, frame_seconds, steps, delay=0.0, end_command=False):
        super().__init__(daemon=True)
        self.ee, self.node, self.frame_seconds, self.steps = ee, node, frame_seconds, steps
        self.delay, self.end_command = delay, end_command
        self.used = []                     # per step: (node 0 input, node 1 input)
        self.stop = threading.Event()

    @staticmethod
    def marker(node, seq):
        return 0x10000000 * (node + 1) + seq

    def exchange(self):
        m, ee = M, self.ee
        seq = ee.mem[m['link_sequence']]
        word = self.marker(self.node, seq)
        cmd = 0x80 if self.end_command and seq >= self.steps // 2 else 0
        frame = [word] + [0] * (FRAME // 4 - 2) + [cmd << 24]
        for i, w in enumerate(frame):
            ee.mem[m['frame_buffer'] + 4 * i] = w
        ee.mem[m['link_sequence']] = seq + 1

    def run(self):
        m, ee = M, self.ee
        time.sleep(self.delay)
        ee.mem[m['link_go']] = 1
        ee.mem[m['link_sequence']] = 1
        ee.mem[m['race_enabled']] = 1
        self.exchange()                    # the first exchange
        while len(self.used) < self.steps and not self.stop.is_set():
            time.sleep(self.frame_seconds)
            if not ee.mem.get(m['race_enabled']):
                continue                   # send() returned 0: no step this frame
            slot0 = ee.mem[m['frame_buffer']]
            slot1 = ee.mem.get(m['frame_buffer'] + FRAME, 0)
            if ee.mem[m['frame_buffer'] + FRAME - 4] >> 24 == 0x80:
                break                      # our END: the command exchange takes over
            self.used.append((slot0, slot1) if self.node == 0 else (slot1, slot0))
            self.exchange()
        ee.mem[m['race_enabled']] = 0      # link_disable, the semaphores deleted
        ee.mem[m['link_go']] = 0xFFFFFFFF


class LockstepTests(unittest.TestCase):
    def race(self, a_frame, b_frame, steps=150, delay=0.0, end_command=False):
        a, b = EE('a'), EE('b')
        ca = Console(a, 0, a_frame, steps, end_command=end_command)
        cb = Console(b, 1, b_frame, steps, delay=delay)
        r = GT3PineRelay()
        ca.start(); cb.start()
        while not all(ee.mem.get(M['race_enabled']) for ee in (a, b)):
            time.sleep(.0005)
        r.race((a, b), threading.Event(), time.monotonic() + 20)
        ca.stop.set(); cb.stop.set(); ca.join(); cb.join()
        return r, a, b, ca, cb

    @staticmethod
    def locked_end(ca, cb):
        # the fake consoles stop on a step count, not on END: the last steps
        # of the later one run after the other has left (free copy)
        return min(len(ca.used), len(cb.used)) - 2

    def test_consoles_at_different_speeds_step_on_identical_inputs(self):
        r, a, b, ca, cb = self.race(.010, .016, steps=80)
        n = self.locked_end(ca, cb)
        start = max(r.lockstep_stats['start_seq'])
        self.assertGreater(n - start, 60)
        self.assertEqual(ca.used[start:n], cb.used[start:n])
        for x, y in ca.used[start:n]:
            # every step uses both nodes' input of the same exchange
            self.assertEqual(x & 0xFFFFFFF, y & 0xFFFFFFF)
        self.assertEqual(r.lockstep_stats['overruns'], [0, 0])
        self.assertLessEqual(r.lockstep_stats['max_lead'], 2)
        for ee in (a, b):
            self.assertEqual([ee.mem[s] for s in REPLY_SIZE_SITES], [REPLY_SIZE_ORIGINAL] * 4)

    def test_late_start_is_caught_up_then_locked(self):
        r, a, b, ca, cb = self.race(.010, .010, steps=80, delay=.15)
        n = self.locked_end(ca, cb)
        start = max(r.lockstep_stats['start_seq'])
        self.assertEqual(ca.used[start:n], cb.used[start:n])
        self.assertGreater(n - start, 50)

    def test_without_the_gate_the_inputs_drift_apart(self):
        self.addCleanup(setattr, relay_module, 'LOCKSTEP', relay_module.LOCKSTEP)
        relay_module.LOCKSTEP = False
        r, a, b, ca, cb = self.race(.003, .012, steps=60)
        n = min(len(ca.used), len(cb.used))
        self.assertNotEqual(ca.used[:n], cb.used[:n])

    def test_end_command_hands_over_to_free_copy_and_reaches_the_peer(self):
        r, a, b, ca, cb = self.race(.004, .004, steps=60, end_command=True)
        self.assertEqual(b.mem[M['frame_buffer'] + 2 * FRAME - 4] >> 24, 0x80)
        self.assertEqual(r.gated, [False, False])

    def test_hub_gates_a_console_before_its_peer_starts_so_nothing_is_unmatched(self):
        a, b = EE('a'), EE('b')
        for ee in (a, b):
            ee.mem[M['link_go']] = 0xFFFFFFFF
        ca = Console(a, 0, .010, 80)
        cb = Console(b, 1, .010, 80, delay=.3)      # b loads 0.3 s later
        r = GT3PineRelay()
        stop = threading.Event()
        relay = threading.Thread(target=r.run, args=(a, b, stop, time.monotonic() + 20))
        relay.start()
        time.sleep(.05)
        ca.start(); cb.start()
        ca.join(); cb.join()
        stop.set(); relay.join()
        n = self.locked_end(ca, cb)
        self.assertGreater(n, 60)
        self.assertEqual(ca.used[:n], cb.used[:n])        # from the very first step
        self.assertEqual(r.lockstep_stats['unlocked'], [0, 0])
        self.assertEqual(r.lockstep_stats['unmatched'], [0, 0])
        self.assertEqual(r.lockstep_stats['overruns'], [0, 0])

    def test_failed_release_is_kept_and_retried(self):
        a, b = EE('a'), EE('b')
        for ee in (a, b):
            ee.mem.update({M['race_enabled']: 1, M['link_go']: 1, M['link_sequence']: 5})
        r = GT3PineRelay()
        r.gate_early((a, b), [True, True])
        b.fail_writes = True
        self.assertFalse(r.release_gates((a, b)))
        self.assertEqual(r.gated, [False, True])          # b still owed a release
        b.fail_writes = False
        self.assertTrue(r.release_gates((a, b)))
        self.assertEqual(b.mem[M['race_enabled']], 1)

    def test_ended_session_needs_no_release(self):
        a, b = EE('a'), EE('b')
        for ee in (a, b):
            ee.mem.update({M['race_enabled']: 1, M['link_go']: 1, M['link_sequence']: 5})
        r = GT3PineRelay()
        r.gate_early((a, b), [True, True])
        b.mem[M['link_go']] = 0xFFFFFFFF; b.mem[M['race_enabled']] = 0   # link_disable
        self.assertTrue(r.release_gates((a, b)))
        self.assertEqual(b.mem[M['race_enabled']], 0)

    def test_gate_is_released_if_the_relay_stops_mid_race(self):
        a, b = EE('a'), EE('b')
        for ee in (a, b):
            ee.mem.update({M['race_enabled']: 1, M['link_go']: 1, M['link_sequence']: 5})
        stop = threading.Event()
        threading.Timer(.05, stop.set).start()
        GT3PineRelay().race((a, b), stop, time.monotonic() + 5)
        self.assertEqual((a.mem[M['race_enabled']], b.mem[M['race_enabled']]), (1, 1))


if __name__ == '__main__':
    unittest.main()
