"""Windows reader transport/lifecycle contracts tested with simulated Win32 peers.

These tests run on Linux; native Windows PCSX2 and WinSock still require
separate hardware/OS qualification.
"""
from dataclasses import replace
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
from unittest.mock import patch
import unittest

from arcade_profiles import EX, JP
from hub.arbitration import ArbitrationState, ProtocolChoice
from protocol_registry import load
from hub.manager import EndpointState
from hub.node import ProcessIdentity
from hub.reader_auto import ReaderAuto
from research.loco.stock_uart_bridge_owner import OwnerBridge, cooperative_stop_requested, run_bridge_loop
from research.loco.stock_uart_bridge_probe import BridgeRejected


class Child:
    def __init__(self, argv, kwargs, owner):
        self.argv=argv
        self.owner=owner
        self.code=None
        self.refuse=False
        self.sock=None
        if '--profile-id' in argv:
            revision=argv[argv.index('--profile-id')+1]
            kwargs['stdout'].write(f'OWNER_READER_HANDSHAKE verified {revision}\n')
            kwargs['stdout'].flush()
        elif '--tcp-ready-file' in argv:
            ready=Path(argv[argv.index('--tcp-ready-file')+1])
            ready.write_text('49217\n', encoding='ascii')
        else:
            # Legacy mock only. Windows CI must not require native AF_UNIX.
            path = argv[3] if 'adapters.reader.c1231lr' in argv else argv[1]
            Path(path).touch()

    def poll(self):
        return self.code

    def terminate(self):
        if '--profile-id' in self.argv:
            raise AssertionError('Windows must never TerminateProcess an active bridge')
        self.code=-15
        if self.sock is not None:
            self.sock.close()

    def wait(self, timeout):
        if self.refuse:
            raise subprocess.TimeoutExpired(self.argv, timeout)
        if '--profile-id' in self.argv:
            stop=Path(self.argv[self.argv.index('--stop-file')+1])
            if not stop.exists():
                raise AssertionError('Windows writer has no cooperative stop request')
            for child in self.owner.children:
                if child is not self:
                    child.code=0 # The model sees the bridge socket close.
        self.code=0
        if self.sock is not None:
            self.sock.close()
        return self.code


class WindowsReaderCLITests(unittest.TestCase):
    def test_windows_requires_explicit_disposable_opt_in(self):
        from hub import cli
        with patch.object(cli.sys,'platform','win32'):
            with self.assertRaises(SystemExit) as raised:
                cli.main(['--reader-auto','--reader-exe','dummy.exe',
                          '--slots','28011','--check-config'])
            self.assertEqual(raised.exception.code,2)

    def test_windows_reader_without_native_exe(self):
        from hub import cli
        with patch.object(cli.sys, 'platform', 'win32'):
            self.assertEqual(cli.main(['--reader-auto', '--confirm-disposable',
                                       '--slots', '28011', '--check-config']), 0)

    def test_safe_card_trace_opt_in_requires_reader_and_works_on_windows(self):
        from hub import cli
        with patch.object(cli.sys, 'platform', 'win32'):
            self.assertEqual(cli.main(['--reader-auto', '--reader-trace-cards',
                                       '--confirm-disposable', '--slots', '28011',
                                       '--check-config']), 0)
            with self.assertRaises(SystemExit) as invalid:
                cli.main(['--reader-trace-cards', '--slots', '28011', '--check-config'])
            self.assertEqual(invalid.exception.code, 2)

    def test_windows_reader_config_accepted_with_disposable_opt_in(self):
        from hub import cli
        with patch.object(cli.sys,'platform','win32'):
            rc=cli.main(['--reader-auto','--confirm-disposable',
                         '--reader-exe','dummy.exe','--slots','28011',
                         '--check-config'])
            self.assertEqual(rc,0)


class ReaderAutoWindowsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.t=[100.0]
        self.children=[]
        self.messages=[]
        self.identity=ProcessIdentity(2345,123456789,'windows-filetime')
        self.choice=ProtocolChoice.from_arcade(EX, reader=load(Path(__file__).resolve().parents[1] / 'protocols/cobra.ex.reader.protocol').reader)
        self.selected=ArbitrationState(self.choice,1,None,None,False)
        self.node=EndpointState(endpoint='28011',address='28011',slot=1,
            info=(('nm00021','EX','v'),0),generation=7,connection_epoch=2,
            process=self.identity,match='observation-only',protocol_id='cobra.ex',engine='system2x6-observe-v1',
            observed_identity=self.choice.identity,protocol_relation='selected')
        def popen(argv,**kwargs):
            obj=Child(argv,kwargs,self)
            self.children.append(obj)
            return obj
        self.mgr=ReaderAuto(None,Path(self.tmp.name)/'cards',
            host_platform='win32',process_identity=lambda pid:self.identity,
            clock=lambda:self.t[0],popen=popen,notice=self.messages.append)
        self.addCleanup(self.mgr.close)

    def step(self,node=None):
        self.mgr.advance([node or self.node],self.selected)

    def test_windows_builtin_reader_needs_no_compiler_or_executable(self):
        self.mgr.close()
        self.mgr = ReaderAuto(None, Path(self.tmp.name) / 'cards',
                              host_platform='win32', process_identity=lambda pid: self.identity,
                              clock=lambda: self.t[0],
                              popen=lambda argv, **kwargs: self._spawn_builtin(argv, kwargs),
                              notice=self.messages.append)
        self.addCleanup(self.mgr.close)
        self.step(); self.step(); self.step()
        self.assertEqual(self.children[0].argv[:3],
                         [sys.executable, '-m', 'adapters.reader.c1231lr'])
        self.assertIn('--expected-pid', self.children[1].argv)
        self.assertIn('--reader-tcp-port', self.children[1].argv)
        self.assertNotIn('--reader-socket', self.children[1].argv)
        self.assertTrue(self.mgr.active['28011'].authenticated)

    def _spawn_builtin(self, argv, kwargs):
        obj = Child(argv, kwargs, self)
        self.children.append(obj)
        return obj

    def test_missing_af_unix_does_not_block_builtin_windows_reader(self):
        original = getattr(socket, 'AF_UNIX', None)
        if original is not None:
            del socket.AF_UNIX
        try:
            manager = ReaderAuto(None, Path(self.tmp.name) / 'without-afunix',
                                 host_platform='win32',
                                 process_identity=lambda pid: self.identity,
                                 clock=lambda: self.t[0],
                                 popen=lambda argv, **kwargs: self._spawn_builtin(argv, kwargs),
                                 notice=self.messages.append)
            self.addCleanup(manager.close)
            manager.advance([self.node], self.selected)
            manager.advance([self.node], self.selected)
            self.assertEqual(len(manager.active), 1)
            self.assertIn('--reader-tcp-port', self.children[-1].argv)
        finally:
            if original is not None:
                socket.AF_UNIX = original

    def test_windows_tcp_endpoint_and_peer_generation_command(self):
        self.step();self.step();self.step()
        self.assertEqual(len(self.children),2)
        model,bridge=self.children
        self.assertIn('--tcp-ready-file',model.argv)
        self.assertIn('--reader-tcp-port',bridge.argv)
        self.assertEqual(bridge.argv[bridge.argv.index('--pine')+1],'28011')
        self.assertEqual(bridge.argv[bridge.argv.index('--expected-pid')+1],'2345')
        self.assertEqual(bridge.argv[bridge.argv.index('--expected-start-ticks')+1],str(self.identity.start_ticks))
        self.assertTrue(self.mgr.active['28011'].authenticated)
        self.step()
        self.assertEqual(len(self.children),2)

    def test_windows_jp_protocol_uses_exact_revision_and_own_cards(self):
        jp=load(Path(__file__).resolve().parents[1] / 'protocols/cobra.jp.reader.protocol')
        self.choice=ProtocolChoice.from_arcade(JP,reader=jp.reader)
        self.selected=ArbitrationState(self.choice,2,None,None,False)
        self.node=replace(self.node,protocol_id='cobra.jp',observed_identity=self.choice.identity)
        self.step();self.step();self.step()
        self.assertEqual(len(self.children),2)
        bridge=self.children[-1]
        self.assertEqual(bridge.argv[bridge.argv.index('--profile-id')+1],'cobra.jp')
        self.assertIn('--expected-pid',bridge.argv)
        session=self.mgr.active['28011']
        self.assertTrue(str(session.cards).replace('\\','/').endswith('games/cobra.jp/cards'))
        self.assertTrue(session.authenticated)

    def test_windows_cooperative_detach_then_new_generation(self):
        self.step();self.step()
        old=self.mgr.active['28011']
        self.step(replace(self.node,info=(self.node.info[0],2),generation=8))
        self.assertFalse(self.mgr.active)
        self.assertTrue(old.stop_file.parent.exists() is False)
        self.assertEqual([p.poll() for p in self.children],[0,0])
        self.step(replace(self.node,generation=9))
        self.assertEqual(len(self.children),2)
        self.t[0]+=3.1
        self.step(replace(self.node,generation=9))
        self.assertEqual(len(self.children),3)

    def test_windows_unresponsive_writer_quarantines_without_force_kill(self):
        self.step();self.step()
        self.children[1].refuse=True
        self.step(replace(self.node,info=(self.node.info[0],2)))
        self.assertIn('28011',self.mgr.quarantined)
        self.assertEqual(self.children[1].poll(),None)
        self.assertEqual(self.children[0].poll(),None)
        self.children[1].refuse=False
        self.step(replace(self.node,info=(self.node.info[0],2)))
        self.assertFalse(self.mgr.quarantined)

    def test_windows_ineligible_ambiguous_and_changed_process(self):
        self.step(replace(self.node,process=None))
        self.step(replace(self.node,address='/tmp/unix.sock'))
        self.step(replace(self.node,process=ProcessIdentity(2345,123,'wrong')))
        self.step(replace(self.node,match='fingerprint-pending'))
        self.assertFalse(self.children)
        self.step()
        self.assertEqual(len(self.children),1)
        self.mgr.process_identity=lambda pid:ProcessIdentity(2345,543,'windows-filetime')
        self.step()
        self.assertFalse(self.mgr.active)


class WindowsStopRequestTests(unittest.TestCase):
    def test_file_requests_stop_at_next_complete_step_boundary(self):
        with tempfile.TemporaryDirectory() as tmp:
            stop=Path(tmp)/'stop'
            steps=[]
            class FakeBridge:
                def step(self):
                    steps.append('completed')
                    stop.write_text('detach\n')
            ticks=iter((0.0,0.0,0.0,0.0,0.0))
            ended=run_bridge_loop(FakeBridge(),5,1,
                lambda:cooperative_stop_requested(False,stop),
                clock=lambda:next(ticks),sleep=lambda _:None)
            self.assertTrue(ended)
            self.assertEqual(steps,['completed'])
            self.assertFalse(cooperative_stop_requested(False,Path(tmp)/'missing'))


class ObservedWindowsPeerTests(unittest.TestCase):
    class Peer:
        def __init__(self,identity):
            self.identity=identity
            self.epoch=3
        def connection_is_pinned(self,epoch):return self.epoch==epoch
        def connection_process_snapshot(self):return self.epoch,self.identity,False
    def test_expected_process_generation_required(self):
        identity=ProcessIdentity(2345,1234567,'windows-filetime')
        peer=self.Peer(identity)
        bridge=OwnerBridge(peer,None,3,expected_process=identity)
        self.assertEqual(bridge._verified_peer_pid(),2345)
        peer.identity=ProcessIdentity(2345,1234568,'windows-filetime')
        with self.assertRaises(BridgeRejected):bridge._verified_peer_pid()
    def test_observed_not_owned_and_transport_epoch_must_match(self):
        identity=ProcessIdentity(2345,1234567,'windows-filetime')
        peer=self.Peer(identity)
        bridge=OwnerBridge(peer,None,3,expected_process=identity)
        peer.connection_process_snapshot=lambda: (3,identity,True)
        with self.assertRaises(BridgeRejected):bridge._verified_peer_pid()
        peer.connection_process_snapshot=lambda: (4,identity,False)
        with self.assertRaises(BridgeRejected):bridge._verified_peer_pid()


if __name__=='__main__':unittest.main()
