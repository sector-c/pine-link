import json
import struct
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import passive_timing as timing
from pine_sol import Pine


class Socket:
    def __init__(self, fail=False):
        self.sent = []
        self.closed = False
        self.reply = bytearray(struct.pack('<I', 9) + b'\0abcd')
        self.fail = fail

    def sendall(self, data):
        self.sent.append(data)
        if self.fail:
            raise OSError('uncertain exchange')

    def recv(self, n):
        data = bytes(self.reply[:n]); del self.reply[:n]
        return data

    def close(self): self.closed = True


class PassiveTimingTests(unittest.TestCase):
    def test_disabled_no_file_no_clock(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(timing, 'ENABLED', False), \
                patch.object(timing.time, 'perf_counter_ns', side_effect=AssertionError('clock used')):
            root = Path(tmp)
            with timing.capture_session(root, ['a']):
                timing.record('sample', endpoint='a')
            self.assertFalse((root/'passive-timing.json').exists())
            lock = threading.Lock()
            self.assertIs(timing.timed_lock(lock, 'a', 'call'), lock)

    def test_exchange_success_and_failure_preserve_native_behavior(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(timing, 'ENABLED', True):
            root = Path(tmp)
            good, bad = Socket(), Socket(True)
            a, b = Pine('a'), Pine('b')
            a._socket, b._socket = good, bad
            @timing.subsystem('relay')
            def run():
                with timing.capture_session(root, ['a', 'b']):
                    self.assertEqual(a.call(b'x'), b'abcd')
                    with self.assertRaisesRegex(OSError, 'uncertain exchange'):
                        b.call(b'y')
                    self.assertIsNone(b._socket)
            run()
            self.assertEqual(good.sent, [struct.pack('<I',5)+b'x'])
            self.assertEqual(bad.sent, [struct.pack('<I',5)+b'y'])
            self.assertTrue(bad.closed)
            self.assertFalse(a._lock.locked()); self.assertFalse(b._lock.locked())
            events = json.loads((root/'passive-timing.json').read_text())['threads'][0]['events']
            exchanges = [e for e in events if e['event']=='pine_exchange']
            self.assertEqual([e['success'] for e in exchanges], [True,False])
            self.assertEqual(len([e for e in events if e['event']=='pine_lock']),2)
            self.assertTrue(all(e['subsystem']=='relay' for e in events))

    def test_scope_reader_hub_and_overflow(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(timing, 'ENABLED', True), patch.object(timing,'LIMIT',3):
            root = Path(tmp)
            @timing.subsystem('reader')
            def reader():
                for i in range(5): timing.record('test', endpoint='a', n=i)
                timing.record('excluded', endpoint='other')
            with timing.capture_session(root, ['a']):
                worker=threading.Thread(target=reader);worker.start();worker.join()
                @timing.subsystem('hub')
                def hub(): timing.record('test', endpoint='a')
                hub()
            timing.record('excluded',endpoint='a')
            report=json.loads((root/'passive-timing.json').read_text())
            rows={r['events'][0]['subsystem']:r for r in report['threads']}
            self.assertEqual(rows['reader']['overwritten'],2)
            self.assertEqual([e['n'] for e in rows['reader']['events']],[2,3,4])
            self.assertEqual(len(rows['hub']['events']),1)
            self.assertFalse(timing._active)

    def test_startup_prefix_survives_rolling_tail_and_stops_at_native_link(self):
        from tools.analyze_cobra_timing import analyze
        with tempfile.TemporaryDirectory() as tmp, patch.object(timing, 'ENABLED', True), \
                patch.object(timing, 'LIMIT', 3), patch.object(timing, 'STARTUP_RELAY_LIMIT', 4):
            root = Path(tmp)
            @timing.subsystem('relay')
            def run():
                with timing.capture_session(root, ['a']):
                    timing.record('relay_start')
                    timing.record('relay_observation', modes=[2,2], good=[0,0])
                    timing.record('relay_observation', modes=[3,3], good=[32,32])
                    for _ in range(6): timing.record('steady')
            run()
            report = json.loads((root/'passive-timing.json').read_text())
            self.assertEqual([e['event'] for e in report['threads'][0]['events']], ['steady']*3)
            head = report['startup']['threads'][0]
            self.assertEqual([e['event'] for e in head['events']],
                             ['relay_start','relay_observation','relay_observation'])
            self.assertTrue(report['startup']['native_mode3_observed'])
            self.assertEqual(head['truncated'], 0)
            self.assertTrue(analyze(report)['startup']['native_mode3_observed'])

    def test_reader_startup_prefix_has_independent_budget(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(timing, 'ENABLED', True), \
                patch.object(timing, 'STARTUP_OTHER_LIMIT', 2), \
                patch.object(timing, 'STARTUP_READER_LIMIT', 6):
            root = Path(tmp)
            @timing.subsystem('reader')
            def reader():
                for n in range(5):
                    timing.record('reader_step', endpoint='a', n=n)
            with timing.capture_session(root, ['a']):
                worker = threading.Thread(target=reader)
                worker.start(); worker.join()
                for n in range(5):
                    timing.record('hub_sample', endpoint='a', n=n)
            startup = json.loads((root/'passive-timing.json').read_text())['startup']
            self.assertEqual(startup['reader_limit'], 6)
            rows = {r['events'][0]['subsystem']: r for r in startup['threads']}
            self.assertEqual(rows['reader']['truncated'], 0)
            self.assertEqual(len(rows['reader']['events']), 5)
            self.assertEqual(rows['unclassified']['truncated'], 3)

    def test_startup_prefix_discloses_truncation_without_link(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(timing, 'ENABLED', True), \
                patch.object(timing, 'STARTUP_OTHER_LIMIT', 2):
            root = Path(tmp)
            with timing.capture_session(root, ['a']):
                for n in range(5): timing.record('sample', endpoint='a', n=n)
            report = json.loads((root/'passive-timing.json').read_text())
            self.assertFalse(report['startup']['native_mode3_observed'])
            self.assertEqual(report['startup']['threads'][0]['truncated'],3)
            self.assertEqual([e['n'] for e in report['startup']['threads'][0]['events']],[0,1])

    def test_exception_flush_and_no_retry(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(timing, 'ENABLED', True):
            root=Path(tmp)
            with self.assertRaisesRegex(RuntimeError,'native failure'):
                with timing.capture_session(root,['a']):
                    timing.record('before_failure',endpoint='a')
                    raise RuntimeError('native failure')
            self.assertTrue((root/'passive-timing.json').exists())
            self.assertFalse(timing._active)



class TimingAnalysisTests(unittest.TestCase):
    def test_nested_check_wait_not_double_counted(self):
        from tools.analyze_cobra_timing import analyze
        ms=1000000
        def event(kind,start,end,**extra):
            return dict(event=kind,subsystem='relay',endpoint='a',t_ns=end*ms,
                        start_ns=start*ms,**extra)
        rows=[event('pine_lock',1,3,operation='connection_process_snapshot',wait_ns=ms,hold_ns=ms,released_ns=3*ms),
              event('peer_check',0,4,duration_ns=4*ms),
              event('pine_lock',4,7,operation='call',wait_ns=ms,hold_ns=2*ms,released_ns=7*ms),
              event('pine_exchange',5,7,end_ns=7*ms,duration_ns=2*ms,success=True),
              event('sleep',7,9,actual_ns=2*ms,requested_ns=500000),
              event('peer_fast_check',9,10,duration_ns=ms),
              event('relay_pass',0,11,duration_ns=11*ms)]
        result=analyze(dict(schema=2,python='test',platform='test',timer_resolution_start=None,
                            timer_resolution_end=None,dropped_thread_events=0,
                            threads=[dict(name='test',overwritten=0,events=rows)]))
        latencies=result['latencies']; key='relay/a/relay_pass/split/'
        self.assertEqual(latencies[key+'checks']['median_ms'],5)
        self.assertEqual(latencies[key+'full_checks']['median_ms'],4)
        self.assertEqual(latencies[key+'fast_checks']['median_ms'],1)
        self.assertEqual(latencies[key+'call_lock_wait']['median_ms'],1)
        self.assertEqual(latencies[key+'exchange']['median_ms'],2)
        self.assertEqual(latencies[key+'sleep']['median_ms'],2)
        self.assertEqual(latencies[key+'unattributed']['median_ms'],1)


if __name__=='__main__': unittest.main()
