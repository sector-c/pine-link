"""Exercise owned integration and actual local reader processes without a guest."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from arcade_profiles import EX, JP
from adapters.reader.c1231lr import ACK, ENQ
from research.cobra_native_readers import OwnedBridge, ReaderPair


def command(op, data=b''):
    body = bytes((len(data)+6, op, 0, 0, 0)) + data + b'\x03'
    crc = 0
    for byte in body:
        crc ^= byte
    return b'\x02' + body + bytes((crc,))


def exchange(sock, request):
    sock.sendall(request)
    def exact(n):
        raw = b''
        while len(raw) < n:
            part = sock.recv(n-len(raw))
            if not part:
                raise EOFError('reader model disconnected')
            raw += part
        return raw
    prefix = exact(1)
    if prefix != b'\x02':
        return prefix
    n = exact(1)
    return prefix+n+exact(n[0])


class ReaderPairTests(unittest.TestCase):
    def fake_peer(self, profile, role):
        return SimpleNamespace(p=object(), profile=profile, role=role,
                               cold_check=Mock(), epoch=5, lease=Mock(),
                               c=SimpleNamespace(pid=123+role))

    def test_owned_bridge_uses_existing_lease(self):
        p = self.fake_peer(EX, 0)
        bridge = OwnedBridge(p, object(), None)
        self.assertIs(bridge.peer, p.p)
        self.assertEqual(bridge.epoch, p.epoch)
        self.assertEqual(bridge._verified_peer_pid(), 123)
        p.lease.assert_called_once()
        p.lease.side_effect = RuntimeError('lost owned lease')
        with self.assertRaisesRegex(RuntimeError, 'lost owned lease'):
            bridge._verified_peer_pid()

    def test_reject_shared_pine_object(self):
        with tempfile.TemporaryDirectory() as tmp:
            pair = ReaderPair(tmp, Path(tmp)/'state')
            a, b = [self.fake_peer(EX, i) for i in (0, 1)]
            b.p = a.p
            with self.assertRaisesRegex(RuntimeError, 'distinct borrowed'):
                pair.start([a,b])
            pair.close()
            self.assertEqual(pair.models, [])

    def test_real_models_write_print_and_restore_independent_cards(self):
        for profile in (EX, JP):
            with self.subTest(profile=profile.id), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                events = []
                peers = [self.fake_peer(profile, i) for i in (0, 1)]
                pair = ReaderPair(root, root/'state', emit=events.append,
                                  selections={1:'blank',2:'blank'})
                # Only the guest bridge is substituted. The authenticated
                # subprocesses, storage and asynchronous printers are real.
                with patch('research.cobra_native_readers.OwnedBridge') as factory:
                    factory.side_effect = lambda p,s,u: SimpleNamespace(
                        step=Mock(), initial_handshake_logged=True,
                        summary=lambda: {'commands':{}})
                    try:
                        pair.start(peers)
                        pair.step()
                        self.assertEqual(pair.ready,{1,2})
                        for p in peers:p.cold_check.assert_called_once_with(True)
                        for i,row in enumerate(pair.models):
                            self.assertIs(factory.call_args_list[i].args[0],peers[i])
                            sock = row['socket'];sock.settimeout(2)
                            for op,data in ((0xb0,b'1'),(0x7c,b'00\x02TEST')):
                                self.assertEqual(exchange(sock,command(op,data)),bytes((ACK,)))
                            for _ in range(4):exchange(sock,bytes((ENQ,)))
                            self.assertEqual(exchange(sock,command(0x53,b'010'+bytes((65+i,))*69)),bytes((ACK,)))
                            self.assertEqual(exchange(sock,command(0x80)),bytes((ACK,)))
                            for _ in range(5):exchange(sock,bytes((ENQ,)))
                        self.assertTrue(all(r['handshake'] for r in pair.summary()))
                    finally:
                        pair.close()
                    pair.close()
                cards = root/'state'/'games'/profile.id/'cards'
                self.assertEqual((cards/'card.bin.1').read_bytes(),b'A'*69)
                self.assertEqual((cards/'card.bin.2').read_bytes(),b'B'*69)
                for i in (1,2):
                    self.assertEqual(json.loads((cards/f'card.{i}.print.json').read_text())['schema'],'cta-print-job-v2')
                    self.assertTrue((cards/f'card.{i}.png').read_bytes().startswith(b'\x89PNG\r\n\x1a\n'))
                    self.assertEqual((root/'state'/'games'/profile.id/'slots'/f'slot-{i}'/'selected_card.current').read_text().strip(),f'card.bin.{i}')
                self.assertEqual([e['slot'] for e in events if e['event']=='reader_handshake'],[1,2])
                self.assertEqual(events[-1],{'event':'reader_disposal','errors':[]})

    def test_fault_and_handshake_deadline(self):
        with tempfile.TemporaryDirectory() as tmp:
            pair = ReaderPair(tmp, Path(tmp)/'state', clock=lambda: 100)
            pair.started = True
            pair.deadline = 99
            proc = Mock();proc.poll.return_value=None
            bridge = Mock();bridge.initial_handshake_logged=False
            pair.models = [dict(slot=1,process=proc,bridge=bridge)]
            with self.assertRaisesRegex(RuntimeError,'handshake timed out'):pair.step()
            proc.poll.return_value=2
            with self.assertRaisesRegex(RuntimeError,'model exited'):pair.step()


class AttachedReaderTests(unittest.TestCase):
    fake_peer = ReaderPairTests.fake_peer

    def test_attached_bridge_refuses_changed_generation(self):
        from research.cobra_native_readers import AttachedBridge
        p = self.fake_peer(EX, 0)
        p.status = Mock(return_value=0)
        identity = Mock(return_value='generation-one')
        bridge = AttachedBridge(p, object(), None, identity, 'generation-one')
        self.assertEqual(bridge._verified_peer_pid(), p.c.pid)
        identity.return_value = 'generation-two'
        with self.assertRaisesRegex(RuntimeError, 'process generation'):
            bridge._verified_peer_pid()
        identity.return_value = 'generation-one'; p.status.return_value = 1
        with self.assertRaisesRegex(RuntimeError, 'running process'):
            bridge._verified_peer_pid()

    def test_late_second_reader_does_not_block_first(self):
        import time
        from research.cobra_native_readers import AttachedReaderPair
        for profile, first in ((EX, 0), (JP, 1)):
            with self.subTest(profile=profile.id), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp); events = []; now = [0.0]; bridges = []
                peers = [self.fake_peer(profile, i) for i in (first, 1-first)]
                for peer in peers: peer.guard = Mock()
                pair = AttachedReaderPair(root, root/'state', emit=events.append,
                                          clock=lambda: now[0], identity=lambda pid: pid)
                def factory(p, sock, ui, identity, generation):
                    self.assertEqual(generation, p.c.pid)
                    bridge = SimpleNamespace(step=Mock(), initial_handshake_logged=True,
                                             summary=lambda: {'commands': {}})
                    bridges.append(bridge); return bridge
                def wait_ready(slot):
                    deadline = time.monotonic()+5
                    while slot not in pair.ready and time.monotonic()<deadline:
                        pair.step(); time.sleep(.01)
                    self.assertIn(slot, pair.ready)
                with patch('research.cobra_native_readers.AttachedBridge', side_effect=factory):
                    try:
                        pair.start(peers[:1]); wait_ready(first+1)
                        self.assertEqual(len(pair.models), 1)
                        now[0] = 120.0  # first reader is already ready, second has its own deadline
                        pair.add(peers[1:]); wait_ready(2-first)
                        self.assertEqual(pair.ready, {1, 2})
                        self.assertGreater(bridges[0].step.call_count, 1)
                        for peer in peers: peer.cold_check.assert_not_called()
                        with self.assertRaisesRegex(RuntimeError, 'distinct borrowed'):
                            pair.add(peers[:1])
                    finally:
                        pair.close()
                self.assertEqual([e['slot'] for e in events if e['event']=='reader_handshake'], [first+1, 2-first])
                self.assertEqual(events[-1], {'event':'reader_disposal','errors':[]})

    def test_attached_start_failure_closes_partial_model(self):
        from research.cobra_native_readers import AttachedReaderPair
        with tempfile.TemporaryDirectory() as tmp:
            p = self.fake_peer(EX, 0); p.guard = Mock()
            pair = AttachedReaderPair(tmp, Path(tmp)/'state', identity=lambda pid: pid)
            with patch('research.cobra_native_readers.subprocess.Popen', side_effect=OSError('launch failed')):
                with self.assertRaisesRegex(OSError, 'launch failed'): pair.start([p])
            pair.close()
            self.assertTrue(pair.models[0]['log'].closed)
            self.assertFalse(pair.models[0]['secret'].exists())
