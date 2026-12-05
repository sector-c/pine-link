"""Tekken 5 DR (NM00026) cab -> Live Monitor relay: offline checks with fake VMs."""
import copy
import json
import struct
import threading
import time
import unittest
from pathlib import Path

from engines.system256_t5dr_live_relay import (
    CAB, MON, CAB_SIGNATURES, MON_SIGNATURES, CLIENT, CAB_MANAGER, SERVER, MON_MANAGER,
    RING_START, RING_END, ENGINE, PROFILE_ID, CAB_REGION, T5LiveRelay, T5SessionUncertain,
    T5Unsupported, classify, cli, fingerprint, hub_hint, GateLedger, ReadRetry, find_pair, default_slots,
    load_profile, find_set)
from protocol_registry import load, scan

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / 'protocols' / 't5dr.nm00026.live.protocol'
IDENT = ('nm00026', '00000000', '')

C = {k: CAB['client'] + v for k, v in CLIENT.items() if k not in ('batch_stride', 'batches')}
CM = {k: CAB['manager'] + v for k, v in CAB_MANAGER.items()}
S = {k: MON['server'] + v for k, v in SERVER.items()}
MM = {k: MON['manager'] + v for k, v in MON_MANAGER.items() if k != 'keybuf_bytes'}
RING = S['ring']


class VM:
    """Word-addressed fake PINE endpoint that records every write."""

    def __init__(self, endpoint, sigs):
        self.endpoint = endpoint
        self.mem = {a: w for a, w in sigs}
        self.writes = []
        self.closed = False

    def info(self):
        return IDENT, 0

    def read(self, a):
        return self.mem.get(a, 0)

    def words(self, addrs):
        return tuple(self.mem.get(a, 0) for a in addrs)

    def block(self, a, n):
        return b''.join(struct.pack('<I', self.mem.get(a + i, 0)) for i in range(0, n, 4))

    def call(self, data):
        out = []
        for i in range(0, len(data), 5):
            assert data[i] == 2
            out.append(struct.pack('<I', self.mem.get(struct.unpack_from('<I', data, i + 1)[0], 0)))
        return b''.join(out)

    def write_words(self, entries):
        for a, v in entries:
            self.writes.append((a, v))
            self.mem[a] = v

    def close(self):
        self.closed = True

    def wrote(self, a):
        return [v for x, v in self.writes if x == a]


def cab_vm(endpoint='cab'):
    vm = VM(endpoint, CAB_SIGNATURES)
    vm.mem.update({CM['active']: 1, CM['state']: 2, C['state']: 2})
    return vm


def mon_vm(endpoint='mon'):
    vm = VM(endpoint, MON_SIGNATURES)
    vm.mem.update({MM['mode']: 3, S['accepting']: 1, RING: RING_START, RING + 4: RING_START,
                   RING + 8: RING_START, RING + 12: RING_END})
    return vm


def stage_batch(cab, b, payload, count=1):
    base = CLIENT['batch_stride'] * b
    pad = payload + b'\0' * (-len(payload) % 4)
    for i in range(0, len(pad), 4):
        cab.mem[C['batch_data'] + base + i] = struct.unpack_from('<I', pad, i)[0]
    cab.mem[C['batch_busy'] + base] = 1
    cab.mem[C['batch_count'] + base] = count
    cab.mem[C['batch_len'] + base] = len(payload)


def ring_bytes(mon, start, n):
    raw = b''.join(struct.pack('<I', mon.mem.get(S['ring_data'] + a, 0))
                   for a in range(start & ~3, start + n + 4, 4))
    return raw[start & 3:(start & 3) + n]


def quiet(*_a, **_k):
    pass


class Profile(unittest.TestCase):
    def test_shipped_profile_loads(self):
        p = load(PROFILE)
        self.assertEqual((p.id, p.engine, p.identity), (PROFILE_ID, ENGINE, IDENT))
        reg = scan(ROOT / 'protocols')
        self.assertIn(IDENT, reg.entries)
        self.assertFalse([i for i in reg.issues if 't5dr' in i])

    def tampered(self, edit):
        d = json.loads(PROFILE.read_text())
        edit(d)
        with self.assertRaises(ValueError):
            load_profile(PROFILE, d)

    def test_rejects_other_addresses_and_signatures(self):
        self.tampered(lambda d: d['roles']['cab']['memory'].update(subnet_flag='0x035CFC5C'))
        self.tampered(lambda d: d['roles']['monitor']['signatures'][0].update(word='0x00000000'))
        self.tampered(lambda d: d['roles']['cab']['signatures'].pop())
        self.tampered(lambda d: d['revision'].update(serial='NM00027'))
        self.tampered(lambda d: d.update(extra=1))


class Roles(unittest.TestCase):
    def test_classify_by_code(self):
        self.assertEqual(classify(cab_vm()), 'cab')
        self.assertEqual(classify(mon_vm()), 'monitor')
        other = cab_vm(); other.mem[CAB_SIGNATURES[0][0]] = 0
        with self.assertRaises(RuntimeError):
            classify(other)

    def test_order_needs_one_of_each(self):
        r = T5LiveRelay()
        cab, mon = r.order(mon_vm('b'), cab_vm('a'))
        self.assertEqual((cab.endpoint, mon.endpoint), ('a', 'b'))
        with self.assertRaises(RuntimeError):
            r.order(cab_vm('a'), cab_vm('b'))

    def test_export_cab_refused_without_writes(self):
        cab, mon = cab_vm(), mon_vm()
        cab.mem[CAB_REGION] = 1   # TED2 reads EXP1 from PS2AC02
        with self.assertRaises(T5Unsupported):
            T5LiveRelay().order(cab, mon)
        with self.assertRaises(T5Unsupported):
            T5LiveRelay().run(cab, mon, threading.Event(), time.monotonic() + 1, quiet)
        self.assertEqual(cab.writes + mon.writes, [])


class Gates(unittest.TestCase):
    def test_gate_set_and_restored(self):
        r, cab = T5LiveRelay(), cab_vm()
        r.open_gate(cab, CAB['subnet_flag'])
        self.assertEqual(cab.read(CAB['subnet_flag']), 1)
        r.close_gates()
        self.assertEqual(cab.wrote(CAB['subnet_flag']), [1, 0])

    def test_gate_refuses_unexpected_value(self):
        r, cab = T5LiveRelay(), cab_vm()
        cab.mem[CAB['subnet_flag']] = 7
        with self.assertRaises(RuntimeError):
            r.open_gate(cab, CAB['subnet_flag'])
        self.assertEqual(cab.writes, [])

    def test_gate_already_open_is_left_alone(self):
        r, cab = T5LiveRelay(), cab_vm()
        cab.mem[CAB['subnet_flag']] = 1
        self.assertEqual(r.open_gate(cab, CAB['subnet_flag']), 'foreign')
        r.close_gates()
        self.assertEqual(cab.writes, [])

    def test_restore_failure_is_reported(self):
        r, cab = T5LiveRelay(), cab_vm()
        r.open_gate(cab, CAB['subnet_flag'])
        orig = cab.write_words
        cab.write_words = lambda e: orig([(a, 1) for a, _ in e])   # guest keeps rewriting 1
        with self.assertRaises(T5SessionUncertain):
            r.close_gates()


class Session(unittest.TestCase):
    def setUp(self):
        self.r, self.cab, self.mon = T5LiveRelay(), cab_vm(), mon_vm()

    def open(self):
        self.r.step(self.cab, self.mon, quiet)
        self.assertTrue(self.r.session)

    def test_waits_for_monitor_listening(self):
        self.mon.mem[MM['mode']] = 1
        self.r.step(self.cab, self.mon, quiet)
        self.assertFalse(self.r.session)
        self.assertEqual(self.cab.writes + self.mon.writes, [])

    def test_waits_for_cab_connect_request(self):
        self.cab.mem[CM['state']] = 6
        self.r.step(self.cab, self.mon, quiet)
        self.assertFalse(self.r.session)

    def test_open_runs_accept_then_connect(self):
        self.mon.mem[MM['keybuf'] + 0x100] = 0xDEAD
        self.open()
        self.assertEqual(self.mon.read(S['connected']), 1)
        self.assertEqual(self.mon.read(MM['accepts']), 1)
        self.assertEqual(self.mon.read(MM['keybuf'] + 0x100), 0)
        self.assertEqual(self.cab.read(C['connected']), 1)
        self.assertEqual(self.cab.writes, [(C['connected'], 1)])

    def test_batch_delivered_and_retired(self):
        self.open()
        self.cab.mem[CM['watchdog']] = 500
        self.mon.mem[MM['watchdog']] = 200
        payload = bytes(range(1, 0x49))
        stage_batch(self.cab, 0, payload, count=2)
        self.r.step(self.cab, self.mon, quiet)
        self.assertEqual(self.cab.read(C['state']), 4)
        self.assertEqual(ring_bytes(self.mon, RING_START, len(payload)), payload)
        self.assertEqual(self.mon.read(RING), RING_START + len(payload))
        self.assertEqual(self.mon.read(RING + 0x10), len(payload))
        self.assertEqual((self.mon.read(MM['watchdog']), self.cab.read(CM['watchdog'])), (0, 0))
        self.assertEqual(self.cab.read(C['batch_busy']), 0)
        self.assertEqual(self.cab.read(C['batch_done']), 1)
        self.assertEqual(self.r.stats['records'], 2)

    def test_ring_wraps(self):
        self.open()
        self.mon.mem[RING] = RING_END - 8
        payload = bytes(range(0x20, 0x34))
        stage_batch(self.cab, 0, payload)
        self.r.step(self.cab, self.mon, quiet)
        self.assertEqual(ring_bytes(self.mon, RING_END - 8, 8), payload[:8])
        self.assertEqual(ring_bytes(self.mon, RING_START, len(payload) - 8), payload[8:])
        self.assertEqual(self.mon.read(RING), RING_START + len(payload) - 8)

    def test_ring_full_holds_batch(self):
        self.open()
        self.mon.mem[RING + 0x10] = RING_END - RING_START - 0x1000
        stage_batch(self.cab, 0, b'abcd')
        self.r.step(self.cab, self.mon, quiet)
        self.assertEqual(self.cab.read(C['batch_busy']), 1)
        self.assertEqual(self.r.stats['ring_full'], 1)

    def test_unsafe_ring_refused(self):
        self.open()
        self.mon.mem[RING + 12] = 0x40000
        stage_batch(self.cab, 0, b'abcd')
        with self.assertRaises(RuntimeError):
            self.r.step(self.cab, self.mon, quiet)

    def test_unsafe_batch_length_refused(self):
        self.open()
        stage_batch(self.cab, 0, b'abcd')
        self.cab.mem[C['batch_len']] = 0x9000
        with self.assertRaises(RuntimeError):
            self.r.step(self.cab, self.mon, quiet)

    def test_monitor_drop_closes_cab(self):
        self.open()
        self.cab.mem[C['state']] = 4
        self.mon.mem[S['connected']] = 0
        self.r.step(self.cab, self.mon, quiet)
        self.assertFalse(self.r.session)
        self.assertEqual((self.cab.read(C['connected']), self.cab.read(C['state'])), (0, 2))

    def test_cab_end_closes_monitor(self):
        self.open()
        self.cab.mem[CM['active']] = 0
        self.r.step(self.cab, self.mon, quiet)
        self.assertFalse(self.r.session)
        self.assertEqual(self.mon.read(S['connected']), 0)


class Run(unittest.TestCase):
    def test_run_opens_and_restores_gates(self):
        cab, mon = cab_vm(), mon_vm()
        r = T5LiveRelay()
        stop = threading.Event()
        stage_batch(cab, 0, b'PInfo...')
        r.run(cab, mon, stop, time.monotonic() + 0.1, quiet)
        self.assertEqual(r.stats['sessions'], 1)
        self.assertGreaterEqual(r.stats['batches'], 1)
        self.assertEqual(cab.wrote(CAB['subnet_flag']), [1, 0])
        self.assertEqual(mon.wrote(MON['subnet_flag']), [1, 0])
        self.assertEqual((cab.read(C['connected']), mon.read(S['connected'])), (0, 0))

    def test_signature_change_stops_run_and_restores(self):
        cab, mon = cab_vm(), mon_vm()
        mon.mem[MON_SIGNATURES[1][0]] = 0
        with self.assertRaises(RuntimeError):
            T5LiveRelay().order(cab, mon)
        r = T5LiveRelay()
        orig = r.guard
        calls = []

        def guard(p, sigs):
            calls.append(1)
            if len(calls) > 2:
                raise RuntimeError('T5DR instruction signature mismatch')
            return orig(p, sigs)
        mon.mem[MON_SIGNATURES[1][0]] = MON_SIGNATURES[1][1]
        r.guard = guard
        r.t['signature_check_seconds'] = 0
        with self.assertRaises(RuntimeError):
            r.run(cab, mon, threading.Event(), time.monotonic() + 5, quiet)
        self.assertEqual(cab.read(CAB['subnet_flag']), 0)
        self.assertEqual(mon.read(MON['subnet_flag']), 0)

    def test_cli_needs_profile(self):
        self.assertEqual(cli(['a', 'b', '--seconds', '0', '--protocol-dir', str(ROOT / 'tests')],
                             lambda e: cab_vm(e)), 2)


class HubRecognition(unittest.TestCase):
    def test_roles_by_code(self):
        self.assertEqual(fingerprint(cab_vm()), 'cab')
        self.assertEqual(fingerprint(mon_vm()), 'monitor')
        export = cab_vm(); export.mem[CAB_REGION] = 1
        self.assertEqual(fingerprint(export), 'cab-export')
        loading = cab_vm(); loading.mem[CAB_SIGNATURES[3][0]] = 0
        self.assertIsNone(fingerprint(loading))

    def test_explicit_link_title(self):
        from hub.identification import explicit_link_title, identify_protocol
        self.assertIn('--t5dr-live', explicit_link_title(cab_vm(), (IDENT, 0)))
        self.assertIn('Live Monitor', explicit_link_title(mon_vm(), (IDENT, 0)))
        export = cab_vm(); export.mem[CAB_REGION] = 1
        self.assertIn('export', explicit_link_title(export, (IDENT, 0)))
        r = identify_protocol(cab_vm(), (IDENT, 0), scan(ROOT / 'protocols'))
        self.assertEqual((r.match, r.choice), ('explicit-only', None))

    def test_hub_never_writes(self):
        cab, mon = cab_vm(), mon_vm()
        hub_hint(cab); hub_hint(mon)
        self.assertEqual(cab.writes + mon.writes, [])


class Flaky(VM):
    """Fails the next N calls with a dropped connection, like a Windows timeout."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.fail = 0

    def _maybe(self):
        if self.fail:
            self.fail -= 1
            raise OSError('timed out')

    def read(self, a):
        self._maybe(); return super().read(a)

    def words(self, addrs):
        self._maybe(); return super().words(addrs)

    def write_words(self, entries):
        self._maybe(); return super().write_words(entries)


class WindowsHardening(unittest.TestCase):
    def test_reads_retried_writes_not(self):
        vm = Flaky('cab', CAB_SIGNATURES)
        r = ReadRetry(vm, sleep=lambda s: None)
        vm.fail = 2
        self.assertEqual(r.read(CAB_SIGNATURES[0][0]), CAB_SIGNATURES[0][1])
        vm.fail = 1
        with self.assertRaises(OSError):
            r.write_words([(0x1000, 1)])
        self.assertEqual(vm.writes, [])

    def test_read_only_call_detection(self):
        from engines.system256_t5dr_live_relay import _read_only
        self.assertTrue(_read_only(b'\x02\0\0\0\0\x02\x10\0\0\0'))
        self.assertTrue(_read_only(b'\x0c\x0d\x0e\x0f'))
        self.assertFalse(_read_only(b'\x06' + b'\0' * 8))

    def test_gate_owed_across_reconnect(self):
        ledger = GateLedger()
        cab, mon = cab_vm(), mon_vm()
        r = T5LiveRelay(ledger=ledger)
        r.open_gate(cab, CAB['subnet_flag'])
        cab.write_words = lambda e: (_ for _ in ()).throw(OSError('gone'))
        self.assertTrue(r.close_gates(final=False))          # unreachable: still owed
        self.assertTrue(ledger.owns(cab, CAB['subnet_flag']))
        again = cab_vm(); again.mem[CAB['subnet_flag']] = 1   # same boot, new connection
        r2 = T5LiveRelay(ledger=ledger)
        r2.open_gate(again, CAB['subnet_flag'])
        self.assertEqual(r2.gates, [(again, CAB['subnet_flag'])])
        self.assertEqual(r2.close_gates(), [])
        self.assertEqual(again.read(CAB['subnet_flag']), 0)

    def test_foreign_gate_left_alone(self):
        cab = cab_vm(); cab.mem[CAB['subnet_flag']] = 1
        r = T5LiveRelay()
        r.open_gate(cab, CAB['subnet_flag'])
        r.close_gates()
        self.assertEqual(cab.writes, [])

    def test_emulator_restart_detected_and_nothing_owed(self):
        cab, mon = cab_vm(), mon_vm()
        ledger = GateLedger()
        r = T5LiveRelay(ledger=ledger)
        r.t['signature_check_seconds'] = 0
        orig = cab.read
        calls = {'n': 0}

        def read(a):
            if a == CAB['subnet_flag'] and cab.mem.get(a) == 1:
                calls['n'] += 1
                if calls['n'] > 2:
                    cab.mem[a] = 0      # the guest rebooted: RAM is fresh
            return orig(a)
        cab.read = read
        with self.assertRaises(RuntimeError):
            r.run(cab, mon, threading.Event(), time.monotonic() + 5, quiet, final=False)
        self.assertFalse(ledger.owed)

    def test_find_pair_skips_empty_and_foreign_slots(self):
        from platforms.transport import Target
        cab, mon = cab_vm('28012'), mon_vm('28015')
        other = VM('28013', ())
        other.info = lambda: (('slus-20243', '00000000', '1.00'), 0)
        vms = {'28012': cab, '28013': other, '28015': mon}
        resolve = lambda s: Target(s, ('tcp', int(s))) if s in vms else None
        pair = find_pair([str(28011 + i) for i in range(8)], lambda e: vms[e], resolve, quiet)
        self.assertEqual(pair, (cab, mon))
        self.assertTrue(other.closed)
        self.assertFalse(cab.closed or mon.closed)

    def test_find_pair_ignores_export_and_ambiguity(self):
        from platforms.transport import Target
        export = cab_vm('1'); export.mem[CAB_REGION] = 1
        vms = {'1': export, '2': mon_vm('2')}
        resolve = lambda s: Target(s, ('tcp', int(s)))
        self.assertIsNone(find_pair(['1', '2'], lambda e: vms[e], resolve, quiet))
        self.assertTrue(export.closed)
        vms = {'1': cab_vm('1'), '2': cab_vm('2'), '3': mon_vm('3')}
        self.assertIsNone(find_pair(['1', '2', '3'], lambda e: vms[e], resolve, quiet))
        self.assertTrue(all(v.closed for v in vms.values()))

    def test_default_slots(self):
        self.assertEqual(default_slots('win32'), [str(28011 + i) for i in range(8)])
        linux = default_slots('linux')
        self.assertTrue(linux[0].endswith('pcsx2.sock') and linux[1].endswith('pcsx2.sock.28012'))

    def test_cli_rejects_one_endpoint(self):
        with self.assertRaises(SystemExit):
            cli(['only-one'], lambda e: cab_vm(e))

    def test_cli_explicit_pair_restores_gates(self):
        vms = {'a': cab_vm('a'), 'b': mon_vm('b')}
        stage_batch(vms['a'], 0, b'PInfo...')
        self.assertEqual(cli(['b', 'a', '--seconds', '0.3', '--protocol-dir', str(ROOT / 'protocols')],
                             lambda e: vms[e]), 0)
        self.assertEqual(vms['a'].wrote(CAB['subnet_flag']), [1, 0])
        self.assertEqual(vms['b'].wrote(MON['subnet_flag']), [1, 0])
        self.assertTrue(vms['a'].closed and vms['b'].closed)


class MultiCab(unittest.TestCase):
    """Three TED1 cabs, one Live Monitor: one session at a time, first come first served."""

    def setUp(self):
        self.cabs = [cab_vm(f'cab{i}') for i in range(3)]
        self.mon = mon_vm()
        self.r = T5LiveRelay()

    def poll(self, pick='rotate'):
        self.r.step_many(self.cabs, self.mon, quiet, pick)

    def test_order_many_needs_one_monitor_and_a_cab(self):
        cabs, mon = T5LiveRelay().order_many(self.cabs + [self.mon], quiet)
        self.assertEqual(([c.endpoint for c in cabs], mon.endpoint), (['cab0', 'cab1', 'cab2'], 'mon'))
        with self.assertRaises(RuntimeError):
            T5LiveRelay().order_many(self.cabs, quiet)
        with self.assertRaises(RuntimeError):
            T5LiveRelay().order_many(self.cabs + [mon_vm('m1'), mon_vm('m2')], quiet)
        with self.assertRaises(RuntimeError):
            T5LiveRelay().order_many([self.cabs[0], self.cabs[0], self.mon], quiet)

    def test_export_cab_skipped_when_others_exist(self):
        self.cabs[1].mem[CAB_REGION] = 1
        cabs, _ = T5LiveRelay().order_many(self.cabs + [self.mon], quiet)
        self.assertEqual([c.endpoint for c in cabs], ['cab0', 'cab2'])
        for c in self.cabs:
            c.mem[CAB_REGION] = 2
        with self.assertRaises(T5Unsupported):
            T5LiveRelay().order_many(self.cabs + [self.mon], quiet)

    def test_only_one_waiting_cab_gets_the_monitor_and_others_are_never_connected(self):
        self.poll()
        self.assertTrue(self.r.session)
        self.assertIs(self.r.current, self.cabs[0])
        self.assertEqual(self.cabs[0].read(C['connected']), 1)
        for c in self.cabs[1:]:
            self.assertEqual(c.writes, [])          # they time out on their own, as if REJECTED
        self.assertEqual(self.r.stats['refused_busy'], 2)
        self.poll()
        self.assertEqual(self.r.stats['refused_busy'], 2)   # counted once per wait

    def test_batches_come_only_from_the_serving_cab(self):
        self.poll()
        stage_batch(self.cabs[0], 0, b'abcd')
        stage_batch(self.cabs[1], 0, b'WXYZ')
        self.poll()
        self.assertEqual(ring_bytes(self.mon, RING_START, 4), b'abcd')
        self.assertEqual(self.cabs[1].read(C['batch_busy']), 1)

    def test_monitor_free_again_serves_next_cab_and_rotate_is_fair(self):
        self.poll()
        self.assertIs(self.r.current, self.cabs[0])
        self.cabs[0].mem[CM['active']] = 0           # match over: cab closes
        self.poll()
        self.assertFalse(self.r.session)
        self.assertIsNone(self.r.current)
        self.mon.mem[S['connected']] = 0
        self.poll()
        self.assertFalse(self.r.session)  # refused matches cannot join late
        for cab in self.cabs[1:]:
            cab.mem[CM['active']] = 0
        self.poll()
        for cab in self.cabs[1:]:
            cab.mem[CM['active']] = 1
        self.cabs[0].mem[CM['active']] = 1
        self.cabs[0].mem[CM['state']] = 2
        self.cabs[0].mem[C['connected']] = 0
        self.cabs[0].mem[C['state']] = 2
        self.poll()
        self.assertIs(self.r.current, self.cabs[1])  # cab0 was served last, so it waits its turn

    def test_pick_first_always_takes_scan_order(self):
        for _ in range(2):
            self.poll('first')
            self.assertIs(self.r.current, self.cabs[0])
            self.cabs[0].mem[CM['active']] = 0
            self.poll('first')
            self.mon.mem[S['connected']] = 0
            self.cabs[0].mem.update({CM['active']: 1, CM['state']: 2, C['connected']: 0, C['state']: 2})

    def test_no_session_while_monitor_not_listening(self):
        self.mon.mem[MM['mode']] = 10
        self.poll()
        self.assertFalse(self.r.session)
        self.assertEqual([c.writes for c in self.cabs], [[], [], []])

    def test_lag_reads_received_minus_played(self):
        self.mon.mem[MM['play_frame']] = 100
        self.mon.mem[MM['recv_frames']] = 460
        self.assertEqual(self.r.monitor_lag(self.mon), 360)
        self.mon.mem[MM['recv_frames']] = 50
        self.assertEqual(self.r.monitor_lag(self.mon), 0)

    def test_run_many_opens_and_restores_every_gate(self):
        ev = threading.Event()
        threading.Timer(.4, ev.set).start()
        self.r.run_many(self.cabs + [self.mon], ev, time.monotonic() + 5, quiet, pick='rotate')
        for c in self.cabs:
            self.assertEqual(c.wrote(CAB['subnet_flag']), [1, 0])
        self.assertEqual(self.mon.wrote(MON['subnet_flag']), [1, 0])
        self.assertEqual(self.r.stats['sessions'], 1)

    def test_find_set_takes_several_cabs(self):
        vms = {str(i): v for i, v in enumerate(self.cabs + [self.mon])}
        for v in vms.values():
            v.mem[CAB_REGION] = v.mem.get(CAB_REGION, 0)
        resolve = lambda slot: type('T', (), {'address': slot})() if slot in vms else None
        got = find_set(['0', '1', '2', '3', '4'], lambda e: vms[e], resolve, quiet)
        self.assertEqual([c.endpoint for c in got], ['cab0', 'cab1', 'cab2', 'mon'])
        self.assertIsNone(find_set(['0', '1'], lambda e: vms[e], resolve, quiet))


if __name__ == '__main__':
    unittest.main()
