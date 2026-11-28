import argparse
import io
import hashlib
import json
import unittest
from types import SimpleNamespace

from research.cobra_frame_session import PendingDriver, display_id, run


class Clock:
    def __init__(self): self.now = 0
    def __call__(self): return self.now
    def sleep(self, n): self.now += n


class Client:
    def __init__(self): self.counter, self.vm = 65535, 1
    def read(self, _): return self.counter
    def status(self): return self.vm


class DriverTests(unittest.TestCase):
    def setUp(self):
        self.clients = [Client(),Client()]
        self.relay = SimpleNamespace(clients=self.clients,ctx=0x1000)
        self.clock = Clock()
        self.calls = []

    def driver(self, effect):
        def request(i):
            self.calls.append(i)
            effect(i)
        return PendingDriver(self.relay, request, clock=self.clock, sleep=self.clock.sleep)

    def test_pending_only_and_wrap(self):
        self.driver(lambda i:setattr(self.clients[i],'counter',0)).advance((1,))
        self.assertEqual(self.calls,[1])
        self.assertEqual([p.counter for p in self.clients],[65535,0])

    def test_stable_no_progress_returns_pending(self):
        self.driver(lambda i:None).advance((0,))
        self.assertGreaterEqual(self.clock.now,.16)
        self.assertEqual(self.calls,[0])

    def test_overadvance_and_nonpending_rejected(self):
        with self.assertRaisesRegex(RuntimeError,'multiple'):
            self.driver(lambda i:setattr(self.clients[i],'counter',1)).advance((0,))
        self.clients[0].counter=65535
        with self.assertRaisesRegex(RuntimeError,'unexpected cabinet'):
            self.driver(lambda i:setattr(self.clients[1],'counter',0)).advance((0,))

    def test_running_and_stalled(self):
        self.clients[1].vm=0
        with self.assertRaisesRegex(RuntimeError,'started unpaused'):
            self.driver(lambda i:None).advance((0,))
        self.clients[1].vm=1
        with self.assertRaisesRegex(RuntimeError,'stable pause'):
            self.driver(lambda i:setattr(self.clients[i],'vm',0)).advance((0,))

    def test_invalid_pending_and_display(self):
        for p in ((), (0,0), (2,), (1,0), (True,)):
            with self.assertRaises(RuntimeError): self.driver(lambda i:None).advance(p)
        self.assertEqual(display_id(':7.0'),7)
        for d in ('remote:1', ':01', ':1.1', 'localhost:2'):
            with self.assertRaises(argparse.ArgumentTypeError): display_id(d)

    def test_run_requires_valid_bound(self):
        for n in (0,10001,True):
            with self.assertRaises(ValueError): run(None,None,io.StringIO(),n)

    def test_run_records_exact_sources(self):
        raw = [b'J1abcde', b'J1fghij']
        calls = []
        relay = SimpleNamespace(clients=self.clients,
            inspect_pair=lambda:calls.append('preflight'),
            inspect=lambda client,i:({},raw[i]),
            exchange_bounded=lambda advance:{'before':[{'source_sha256':hashlib.sha256(x).hexdigest()} for x in raw]})
        trace = io.StringIO()
        self.assertEqual(run(relay, SimpleNamespace(advance=lambda _:None), trace, 1),1)
        self.assertEqual(calls,['preflight'])
        self.assertEqual(json.loads(trace.getvalue())['source_payloads'],[x.hex() for x in raw])
        relay.exchange_bounded = lambda advance:{'before':[{'source_sha256':'bad'}]*2}
        with self.assertRaisesRegex(RuntimeError,'captured source'):
            run(relay, SimpleNamespace(advance=lambda _:None), io.StringIO(), 1)
