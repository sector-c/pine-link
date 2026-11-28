import os
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from research.cobra_managed import OwnedPair, OwnedPine, ManagedDriver, Stopped, cabinet, drive


class Proc:
    def __init__(self, pid, stubborn=False):
        self.pid, self.returncode, self.stubborn = pid, None, stubborn
        self.calls = []
    def poll(self): return self.returncode
    def terminate(self):
        self.calls.append('terminate')
        if not self.stubborn: self.returncode = 0
    def kill(self): self.calls.append('kill'); self.returncode = -9
    def wait(self, timeout):
        if self.returncode is None: raise subprocess.TimeoutExpired('fake', timeout)
        return self.returncode


class ManagedTests(unittest.TestCase):
    def test_dispose_all_and_escalate(self):
        a,b=Proc(1),Proc(2,True); pair=OwnedPair([a,b])
        self.assertEqual(pair.dispose(),[0,-9]);self.assertEqual(b.calls,['terminate','kill'])
        with self.assertRaises(Stopped):pair.check()
    def test_unexpected_exit_contained(self):
        a,b=Proc(1),Proc(2); pair=OwnedPair([a,b]);a.returncode=0
        with self.assertRaisesRegex(RuntimeError,'exited'):pair.check()
        self.assertEqual(pair.dispose(),[0,0]);self.assertEqual(b.calls,['terminate'])
    def test_duplicate_handles(self):
        with self.assertRaises(ValueError):OwnedPair([Proc(1),Proc(1)])
    @unittest.skipUnless(hasattr(socket,'SO_PEERCRED'),'Linux credentials')
    def test_socket_peer_and_no_reconnect(self):
        with tempfile.TemporaryDirectory() as d, socket.socket(socket.AF_UNIX) as server:
            path=str(Path(d)/'pcsx2.sock');server.bind(path);server.listen()
            pair=OwnedPair([Proc(os.getpid()),Proc(os.getpid()+1)])
            p=OwnedPine(path,pair.processes[0],pair)
            s=p._connect();conn,_=server.accept();conn.close();p.close();p.armed=True
            with self.assertRaisesRegex(RuntimeError,'no reconnect'):p._connect()
            wrong=OwnedPine(path,pair.processes[1],pair)
            with self.assertRaisesRegex(RuntimeError,'not the owned'):wrong._connect()
            self.assertIsNone(wrong._socket)
    @unittest.skipUnless(hasattr(socket,'SO_PEERCRED'),'Linux Unix socket')
    def test_replaced_socket_rejected(self):
        with tempfile.TemporaryDirectory() as d, socket.socket(socket.AF_UNIX) as a, socket.socket(socket.AF_UNIX) as b:
            path=str(Path(d)/'pcsx2.sock');a.bind(path);pair=OwnedPair([Proc(1),Proc(2)])
            p=OwnedPine(path,pair.processes[0],pair);os.unlink(path);b.bind(path)
            with self.assertRaisesRegex(RuntimeError,'replaced'):p._connect()
    def test_worker_lifecycle(self):
        for failure in (False,True):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as d:
                pair=OwnedPair([Proc(1),Proc(2)]);clients=[Mock(armed=False),Mock(armed=False)]
                s=Mock(clients=tuple(reversed(clients)),map=SimpleNamespace(profile='ex'))
                def init(timeout,health,before_write):
                    health();before_write();return {'revision':'cobra.ex','cabinet_endpoints':['b','a']}
                s.initialize.side_effect=init
                def relay(*args,**kwargs):
                    self.assertTrue(all(p.armed for p in clients));self.assertEqual(args[0],s.clients)
                    if failure:raise RuntimeError('lost receipt')
                driver=ManagedDriver(pair,d,1,1,startup=lambda _:s,relay=relay)
                if failure:
                    with self.assertRaises(RuntimeError):drive(driver,clients)
                else:drive(driver,clients)
                self.assertEqual(driver.exit_codes,[0,0]);self.assertFalse(driver.worker.is_alive())
                self.assertTrue((Path(d)/'disposal.json').exists())
                for p in clients:p.close.assert_called_once()
    def test_cancellation_before_write(self):
        with tempfile.TemporaryDirectory() as d:
            pair=OwnedPair([Proc(1),Proc(2)]);clients=[Mock(armed=False),Mock(armed=False)]
            entered=threading.Event();s=Mock()
            def init(timeout,health,before_write):
                entered.set()
                while True:health();time.sleep(.001)
            s.initialize.side_effect=init
            driver=ManagedDriver(pair,d,1,1,startup=lambda _:s)
            driver.poll(clients);self.assertTrue(entered.wait(1));driver.close(clients)
            self.assertEqual(driver.state,'stopped');self.assertFalse(any(p.armed for p in clients))
    def test_hub_lease_contract(self):
        from hub.manager import HubManager
        from hub.node import ProcessIdentity

        class Client:
            def __init__(self, endpoint, process, pair=None):
                self.endpoint, self.process, self.pair = endpoint, process, pair
                self.armed = False
                self.connected = False
                self.pinned = None
                self.probes = 0
            def probe(self):
                self.probes += 1
                if self.process.poll() is not None or (self.pair and self.pair.stop.is_set()):
                    return None
                self.connected = True
                return (('nm00021','00000000','1.00'), 0)
            def connection_snapshot(self):
                return (1, self.process.pid) if self.connected else None
            def pin_connection(self, epoch):
                assert self.connected and self.pinned is None
                self.pinned = epoch
            def unpin_connection(self, epoch):
                assert self.pinned == epoch
                self.pinned = None
            def close(self):
                self.connected = False

        for mode in ('normal', 'worker-fault', 'generation-loss', 'cleanup-fault', 'unverified'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as d:
                pair = OwnedPair([Proc(28011), Proc(28012)])
                clients = [Client(str(p.pid), p, pair) for p in pair.processes]
                other = Client('28013', Proc(28013))
                by_endpoint = {p.endpoint: p for p in clients + [other]}
                def identity(pid):
                    p = by_endpoint[str(pid)].process
                    if p.poll() is not None or (mode == 'unverified' and pid == 28012):
                        return None
                    return ProcessIdentity(pid, 1, 'test-boot')
                hub = HubManager(tuple(by_endpoint), client_factory=by_endpoint.__getitem__,
                                 probe=Client.probe, identity_provider=identity)
                try:
                    s = Mock(clients=tuple(clients), map=SimpleNamespace(profile='ex'))
                    def init(timeout, health, before_write):
                        health(); before_write()
                        return {'revision':'cobra.ex', 'cabinet_endpoints':['28011','28012']}
                    s.initialize.side_effect = init
                    def relay(*args, **kwargs):
                        self.assertTrue(all(p.armed and p.pinned == 1 for p in clients))
                        if mode == 'worker-fault':
                            raise RuntimeError('lost receipt')
                        if mode == 'generation-loss':
                            clients[0].connected = False
                            while True:
                                pair.check(); time.sleep(.001)
                    driver = ManagedDriver(pair, d, 1, 1, startup=lambda _:s, relay=relay)
                    if mode == 'cleanup-fault':
                        original = driver.close
                        def failed_close(ps):
                            original(ps)
                            raise RuntimeError('cleanup not confirmed')
                        driver.close = failed_close
                    if mode == 'normal':
                        drive(driver, clients, hub=hub)
                        self.assertEqual(driver.state, 'finished')
                    elif mode == 'unverified':
                        with self.assertRaisesRegex(RuntimeError, 'process and transport evidence'):
                            drive(driver, clients, hub=hub)
                        self.assertIsNone(driver.worker)
                        driver.close(clients)
                    else:
                        with self.assertRaisesRegex(RuntimeError, 'hub (session fault|lease cleanup failed)'):
                            drive(driver, clients, hub=hub)
                    self.assertFalse(hub.closed)
                    self.assertEqual(hub.snapshot()[2].state, 'detected')
                    self.assertTrue(all(p.poll() is not None for p in pair.processes))
                    self.assertTrue(all(p.pinned is None for p in clients))
                    self.assertEqual(hub.cleanup_failed, mode == 'cleanup-fault')
                    self.assertEqual(any(n.quarantined for n in hub.snapshot()), mode == 'cleanup-fault')
                finally:
                    hub.close()
                    pair.dispose()

    def test_client_close_failure_still_disposes_both(self):
        with tempfile.TemporaryDirectory() as d:
            pair=OwnedPair([Proc(1),Proc(2)]);clients=[Mock(),Mock()]
            clients[0].close.side_effect=OSError('close failed')
            driver=ManagedDriver(pair,d,1,1)
            with self.assertRaisesRegex(RuntimeError,'PINE close failed'):driver.close(clients)
            self.assertEqual(driver.exit_codes,[0,0]);clients[1].close.assert_called_once()
