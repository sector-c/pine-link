import io
import struct
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from research.cobra_pine_frame_session import (NativeFrameClock, NativeDriver, run,
    CAPABILITY, REQUEST, POLL, MAGIC, QUEUED, RUNNING, COMPLETE, CANCELLED)


class Time:
    def __init__(self): self.t = 0
    def __call__(self): return self.t
    def sleep(self, delay): self.t += delay


class Client:
    def __init__(self, cap=MAGIC):
        self.cap = cap
        self.vm = 1
        self.counter = 65535
        self.requests = []
        self.polls = []
        self.advance = 1
        self.states = [QUEUED, RUNNING, COMPLETE]
        self.lose_reply = False
        self.wrong_ticket = False
        self.short_reply = False
    def status(self): return self.vm
    def read(self, address): return self.counter
    def call(self, data):
        if data == bytes([CAPABILITY]):
            if self.cap is None: raise RuntimeError('PINE rejected command')
            result = self.cap
        else:
            opcode,ticket = struct.unpack('<BI',data)
            if opcode == REQUEST:
                self.requests.append(ticket)
                if self.lose_reply: raise EOFError('lost request reply')
                result = ticket + self.wrong_ticket
            elif opcode == POLL:
                self.polls.append(ticket)
                result = self.states.pop(0) if len(self.states)>1 else self.states[0]
                if result == COMPLETE: self.counter = (self.counter + self.advance) & 65535
            else:
                raise AssertionError('unexpected command')
        return b'\0' if self.short_reply else struct.pack('<I',result)


class NativeTests(unittest.TestCase):
    def setUp(self): self.time = Time()
    def clock(self, client):
        return NativeFrameClock(client, clock=self.time, sleep=self.time.sleep)
    def pair(self, a=None,b=None):
        relay=SimpleNamespace(clients=(a or Client(),b or Client()),ctx=0x1000,inspect_pair=Mock())
        return relay, NativeDriver(relay, clock=self.time, sleep=self.time.sleep)
    def test_capability_rejected_before_publication(self):
        for cap in (None, 0, 0x31434651):
            relay,driver=self.pair(b=Client(cap))
            relay.exchange_bounded=Mock()
            with self.assertRaises(RuntimeError): run(relay,driver,io.StringIO(),1)
            relay.exchange_bounded.assert_not_called()
            self.assertFalse(any(c.requests for c in relay.clients))
    def test_exact_ticket_and_polling(self):
        c=Client(); f=self.clock(c); f.preflight(); f.step()
        self.assertEqual(c.requests,[1]); self.assertEqual(c.polls,[1,1,1]); self.assertEqual(c.counter,0)
        f.step(); self.assertEqual(c.requests,[1,2])
    def test_ambiguous_request_never_replayed(self):
        c=Client(); f=self.clock(c); f.preflight(); c.lose_reply=True
        with self.assertRaises(EOFError): f.step()
        with self.assertRaises(RuntimeError): f.step()
        self.assertEqual(c.requests,[1])
    def test_timeout_latched(self):
        c=Client(); c.states=[RUNNING]; f=self.clock(c); f.preflight()
        with self.assertRaisesRegex(RuntimeError,'timeout'): f.step(timeout=.01)
        with self.assertRaises(RuntimeError): f.step()
        self.assertEqual(c.requests,[1])
    def test_bad_reply_or_cancel(self):
        for attr,val in [('wrong_ticket',True),('short_reply',True),('states',[CANCELLED]),('states',[99])]:
            c=Client(); f=self.clock(c); f.preflight(); setattr(c,attr,val)
            with self.assertRaises(RuntimeError): f.step()
            self.assertTrue(f.failed)
    def test_requires_paused(self):
        c=Client(); c.vm=0
        with self.assertRaises(RuntimeError): self.clock(c).preflight()
        c.vm=1; f=self.clock(c); f.preflight(); c.vm=0
        with self.assertRaises(RuntimeError): f.step()
        self.assertEqual(c.requests,[])
    def test_pending_only_and_wrap(self):
        relay,driver=self.pair(); driver.preflight(); driver.advance((1,))
        self.assertEqual([c.requests for c in relay.clients],[[],[1]])
        self.assertEqual(driver.counters(),(65535,0))
    def test_no_packet_during_video_frame(self):
        relay,driver=self.pair(); relay.clients[0].advance=0
        driver.preflight(); driver.advance((0,1))
        self.assertEqual(driver.counters(),(65535,0))
        driver.advance((0,)); self.assertEqual([c.requests for c in relay.clients],[[1,2],[1]])
    def test_multiple_cycles_abort_before_other_step(self):
        relay,driver=self.pair(); relay.clients[0].advance=2; driver.preflight()
        with self.assertRaisesRegex(RuntimeError,'unexpected packet'):driver.advance((0,1))
        self.assertEqual(relay.clients[1].requests,[])
        with self.assertRaises(RuntimeError):driver.advance((1,))
    def test_invalid_pending_and_run_bound(self):
        for bad in ((),(0,0),(1,0),(2,),(True,)):
            relay,driver=self.pair(); driver.preflight()
            with self.assertRaises(RuntimeError):driver.advance(bad)
            self.assertFalse(any(c.requests for c in relay.clients))
        for n in (0,10001,True):
            with self.assertRaises(ValueError): run(None,None,io.StringIO(),n)
