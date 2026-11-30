"""Controlled, disposable PiNE.READER lifecycle and local socket/PTY tests."""
import os
import select
import socket
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from loco.reader_manager import Cabinet, ReaderController
from pine_reader import main, parse_cabinet


@unittest.skipUnless(sys.platform == 'linux', 'native Linux Unix socket/PTY required')
class ReaderManagerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='pine-reader-test-')
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.exe = self.base / 'fake-reader'
        self.exe.write_text('''#!/usr/bin/env python3
import configparser, os, select, signal, sys, time
c=configparser.ConfigParser();c.read('config.ini')
p=c['config']['serialpath']
open('ready','w').write(p)
fd=os.open(p,os.O_RDWR | os.O_NOCTTY)
signal.signal(signal.SIGTERM,lambda *args:sys.exit(0))
while True:
    readable,_,_=select.select([fd],[],[],.1)
    if readable:
        data=os.read(fd,256)
        if data:os.write(fd,b'\\x06')
''')
        self.exe.chmod(0o700)
        self.names = {1:'cobra.ex',2:None}
        self.clients = []
        self.controller = None
        self.card_state = {1:False,2:False}
        self.time = [0.0]
        self.addCleanup(self.force_close)

    def force_close(self):
        if self.controller is not None and not self.controller._closed:
            self.controller.shutdown(force=True)

    def make(self, *cabinets, quiet=0):
        def pine(ep):
            client=SimpleNamespace(endpoint=ep,close=lambda:None)
            self.clients.append(client)
            return client
        self.controller = ReaderController(cabinets, state_dir=self.base/'data',
            yacardemu=self.exe,quiet_seconds=quiet,
            pine_factory=pine, fingerprint=lambda c:SimpleNamespace(id=self.names[int(c.endpoint[-1])])
            if self.names[int(c.endpoint[-1])] else None,
            card_probe=lambda port:self.card_state[port-19120],
            clock=lambda:self.time[0])
        return self.controller

    def test_auto_starts_and_stops_on_game_change(self):
        manager=self.make(Cabinet(1,'pine1'),quiet=.5)
        self.assertEqual(manager.advance()[0].state,'backend-started')
        session=manager._sessions[1]
        self.assertTrue((session.work/'config.ini').exists())
        config=(session.work/'config.ini').read_text()
        self.assertIn('targetdevice = C1231LR',config)
        self.assertIn('apihost = 127.0.0.1',config)
        self.assertIn('serialparity = even',config)
        self.assertIn('basepath = '+str(self.base/'data/cards/slot-01'),config)
        self.names[1]=None
        self.assertEqual(manager.advance()[0].state,'draining')
        self.time[0]=.51
        self.assertEqual(manager.advance()[0].state,'standby')
        self.assertFalse(manager._sessions)
        self.assertTrue(manager.shutdown())

    def test_card_present_and_unavailable_status_prevent_stop(self):
        m=self.make(Cabinet(1,'pine1'))
        m.advance()
        self.names[1]=None
        self.card_state[1]=True
        self.assertEqual(m.advance()[0].state,'card-in-reader')
        self.assertFalse(m.shutdown())
        self.card_state[1]=False
        self.assertTrue(m.shutdown())
        self.assertTrue(m._closed)

    def test_unknown_card_state_blocks_unload(self):
        m=self.make(Cabinet(1,'pine1'))
        m.advance()
        self.names[1]=None
        m._card_probe=lambda port: (_ for _ in ()).throw(RuntimeError('unavailable'))
        self.assertEqual(m.advance()[0].state,'shutdown-blocked')
        self.assertFalse(m.shutdown())
        self.assertIn(1,m._sessions)

    def test_rejects_symlink_state_directory(self):
        alias = self.base / 'symlink-data'
        alias.symlink_to(self.base)
        with self.assertRaisesRegex(ValueError, 'symbolic-link'):
            ReaderController([Cabinet(1,'pine1')], state_dir=alias,
                yacardemu=self.exe, pine_factory=lambda _:None,
                fingerprint=lambda _:None)

    def test_default_reader_never_unloads_from_stale_yacardemu_card_flag(self):
        # Original YACardEmu C1231BR does not update its hasCard HTTP field.
        # Even an API response of false is not a verified safe card ejection.
        m = ReaderController([Cabinet(1, 'pine1')],
            state_dir=self.base/'unverified-state', yacardemu=self.exe,
            pine_factory=lambda ep: SimpleNamespace(endpoint=ep, close=lambda:None),
            fingerprint=lambda c: SimpleNamespace(id=self.names[1]),
            clock=lambda: self.time[0], quiet_seconds=0)
        self.controller = m
        self.assertEqual(m.advance()[0].state, 'backend-started')
        self.names[1] = None
        row, = m.advance()
        self.assertEqual(row.state, 'shutdown-blocked')
        self.assertIn('automatic unload disabled', row.detail)
        self.time[0] += 120
        self.assertEqual(m.advance()[0].state, 'shutdown-blocked')
        self.assertFalse(m.shutdown())
        self.assertIn(1, m._sessions)
        self.assertTrue(m.shutdown(force=True))
        self.assertTrue(m._closed)

    def test_two_cabinets_isolated(self):
        m=self.make(Cabinet(1,'pine1'),Cabinet(2,'pine2'))
        self.assertEqual([s.state for s in m.advance()],['backend-started','standby'])
        self.names[2]='cobra.jp'
        self.assertEqual([s.state for s in m.advance()],['backend-started','backend-started'])
        self.assertEqual(len(m._sessions),2)
        a,b=m._sessions.values()
        self.assertNotEqual(a.bridge.socket_path,b.bridge.socket_path)
        self.assertNotEqual(a.bridge.slave_path,b.bridge.slave_path)
        self.assertNotEqual(a.work,b.work)
        self.assertNotEqual((a.work/'config.ini').read_text(),(b.work/'config.ini').read_text())
        self.assertTrue(m.shutdown())

    def test_real_bridge_to_managed_backend_ack(self):
        m=self.make(Cabinet(1,'pine1'))
        self.assertEqual(m.advance()[0].state,'backend-started')
        session=m._sessions[1]
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as guest:
            guest.settimeout(1.0)
            guest.connect(str(session.bridge.socket_path))
            request=bytes.fromhex('02 07 10 00 00 00 31 03 25')
            time.sleep(.12)  # fake process needs to open the PTY
            guest.sendall(request)
            self.assertEqual(guest.recv(1),b'\x06')
        self.assertTrue(m.shutdown())

    def test_fault_after_process_exit(self):
        m=self.make(Cabinet(1,'pine1'))
        m.advance()
        p=m._sessions[1].process
        p.terminate();p.wait(timeout=2)
        self.assertEqual(m.advance()[0].state,'fault')
        self.assertNotIn(1,m._sessions)
        self.assertTrue(m.shutdown())

    def test_refuses_bad_cabinets_and_script_requires_opt_in(self):
        with self.assertRaises(ValueError):
            self.make(Cabinet(1,'a'),Cabinet(1,'b'))
        with self.assertRaises(ValueError):
            self.make(Cabinet(1,'a'),Cabinet(2,'a'))
        self.assertEqual(parse_cabinet('1=/tmp/pine'),Cabinet(1,'/tmp/pine'))
        # CLI arguments can be inspected without a live PINE process.
        # Supply the two full-app modules when this isolated testbench is used.
        fake_modules = {'pine_sol': SimpleNamespace(Pine=lambda *_:None),
                        'arcade_profiles':SimpleNamespace(identify=lambda *_:None)}
        with patch.dict(sys.modules, fake_modules):
            self.assertEqual(main(['--cabinet','1=/tmp/pine', '--yacardemu',str(self.exe),
                                   '--state-dir',str(self.base/'preview'),
                                   '--print-endpoints']),0)
            with self.assertRaises(SystemExit) as ex:
                main(['--cabinet','1=/tmp/pine','--yacardemu',str(self.exe)])
            self.assertEqual(ex.exception.code,2)


if __name__=='__main__':unittest.main()
