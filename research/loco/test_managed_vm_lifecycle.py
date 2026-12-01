# SPDX-License-Identifier: GPL-3.0-only
"""Managed lifecycle gate: no memory writes or emulator control in these tests."""
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

from . import managed_vm_lifecycle as m
from . import stock_uart_bridge_owner as owner
from . import stock_uart_bridge_probe as b
from .test_stock_uart_bridge_owner import FakeGuest


class ManagedStateTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.state=self.root/'session.json'
        self.live=dict(format='managed_cobra_guest_epoch_v1',phase='detached',
                       session='0123456789abcdef0123456789abcdef',
                       pine='/tmp/pcsx2.sock.29302', emulator_pid=123,
                       emulator_start_ticks=456,old_bridge_pid=87,old_game='nm00021')

    def save(self,phase):
        state=dict(self.live,phase=phase)
        m._write_state(self.state,state,initial=not self.state.exists())
        return state

    def test_prepare_never_preemptively_declares_shutdown(self):
        detached=[]
        state=m.prepare(87,Path('/tmp/pcsx2.sock.29302'),self.state,
                        detach_bridge=lambda pid,path: (detached.append((pid,path)) or
                           {'status':'bridge_detached'}),
                        snapshot=lambda _:((('nm00021','00000000',''),0),123),
                        start_ticks=lambda _:456)
        self.assertEqual(state['phase'],'detached')
        self.assertEqual(detached,[(87,Path('/tmp/pcsx2.sock.29302'))])
        self.assertEqual(self.state.stat().st_mode & 0o777,0o600)
        self.assertEqual(state['guest_writes_during_shutdown'],0)

    def test_session_state_replay_forbidden(self):
        self.save('detached')
        with self.assertRaisesRegex(m.LifecycleRejected,'already exists'):
            m.prepare(87,Path(self.live['pine']),self.state)

    def test_running_vm_cannot_be_confirmed_shutdown(self):
        self.save('detached')
        with self.assertRaisesRegex(m.LifecycleRejected,'still running'):
            m.confirm_offline(self.state,probe=lambda _: 'running',
                              start_ticks=lambda _:456,sleep=lambda _:None)
        self.assertEqual(m._load_state(self.state)['phase'],'detached')

    def test_requires_three_stable_offline_samples(self):
        self.save('detached');calls=[]
        def probe(_):
            calls.append(1)
            return 'shutdown' if len(calls)!=2 else 'running'
        with self.assertRaisesRegex(m.LifecycleRejected,'still running'):
            m.confirm_offline(self.state,probe=probe,start_ticks=lambda _:456,
                              sleep=lambda _:None)
        self.assertEqual(m._load_state(self.state)['phase'],'detached')

    def test_rejects_process_replacement_during_shutdown(self):
        self.save('detached');calls=[]
        def ticks(_):
            calls.append(1)
            return 456 if len(calls)<3 else 999
        with self.assertRaisesRegex(m.LifecycleRejected,'generation'):
            m.confirm_offline(self.state,probe=lambda _: 'shutdown',
                              start_ticks=ticks,sleep=lambda _:None)

    def test_offline_transition_is_single_use(self):
        self.save('detached')
        state=m.confirm_offline(self.state,probe=lambda _: 'shutdown',
                                start_ticks=lambda _:456,sleep=lambda _:None)
        self.assertEqual(state['observed_shutdown_samples'],3)
        with self.assertRaisesRegex(m.LifecycleRejected,'out of phase'):
            m.confirm_offline(self.state)

    def test_pine_transport_failure_does_not_count_as_offline(self):
        with patch.object(m,'_pine_snapshot',side_effect=TimeoutError('dead')):
            with self.assertRaisesRegex(m.LifecycleRejected,'transport lost'):
                m.shutdown_probe('/tmp/a')
        with patch.object(m,'_pine_snapshot',side_effect=RuntimeError('PINE rejected command')):
            self.assertEqual(m.shutdown_probe('/tmp/a'),'shutdown')
        with patch.object(m,'_pine_snapshot',return_value=((('nm00021','',''),0),123)):
            self.assertEqual(m.shutdown_probe('/tmp/a'),'running')

    def test_mismatched_emulator_identity_rejected(self):
        self.save('armed')
        with self.assertRaisesRegex(m.LifecycleRejected,'generation'):
            m.verify(self.state,start_ticks=lambda _:789)

    def test_verify_refuses_old_or_wrong_pid_handshake(self):
        self.save('armed')
        reader=self.root/'reader.log';bridge=self.root/'bridge.log'
        reader.write_text('CONNECT 7\nTX 7 9 02 07 10 00 00 00 31 03 25\nRX 7 8 02 06 10 30 30 30 03 25\n')
        bridge.write_text('OWNER_MODE_ATTACH '+json.dumps({'pid':999,'io':0})+'\n')
        s=m._load_state(self.state);s.update(reader_log=str(reader),bridge_log=str(bridge))
        m._write_state(self.state,s)
        with self.assertRaisesRegex(m.LifecycleRejected,'not attached'):
            m.verify(self.state,start_ticks=lambda _:456)

    def test_verify_requires_real_reader_0x10_round_trip(self):
        self.save('armed')
        reader=self.root/'reader.log';bridge=self.root/'bridge.log'
        bridge.write_text('OWNER_MODE_ATTACH '+json.dumps({'pid':123,'io':0})+'\n')
        reader.write_text('CONNECT 7\nTX 7 9 02 07 10 00 00 00 31 03 25\n')
        s=m._load_state(self.state);s.update(reader_log=str(reader),bridge_log=str(bridge))
        m._write_state(self.state,s)
        with self.assertRaisesRegex(m.LifecycleRejected,'not yet completed'):
            m.verify(self.state,start_ticks=lambda _:456)
        reader.write_text(reader.read_text()+'RX 7 8 02 06 10 30 30 30 03 25\n')
        self.assertEqual(m.verify(self.state,start_ticks=lambda _:456)['phase'],'verified')
        with self.assertRaisesRegex(m.LifecycleRejected,'requires armed'):
            m.verify(self.state,start_ticks=lambda _:456)

    def test_arm_rejects_guest_started_before_adapter(self):
        self.save('offline')
        with self.assertRaisesRegex(m.LifecycleRejected,'already started'):
            m.arm(self.state,reader_exe=self.root/'missing',reader_socket=self.root/'s',
                  cards_dir=self.root,code_root=self.root,log_dir=self.root,
                  start_ticks=lambda _:456,probe=lambda _:'running')

    def test_fresh_uart_attach_rejects_stale_rx(self):
        p=FakeGuest();p.global_state.update(rx_prod=9,rx_cons=9)
        r=unittest.mock.MagicMock()
        obj=owner.OwnerBridge(p,r,1)
        with patch.object(b.StockUartBridge,'try_attach',return_value=True):
            with self.assertRaisesRegex(b.BridgeRejected,'fresh guest'):
                obj.try_attach()

if __name__=='__main__':unittest.main()

class ReaderCleanupTests(unittest.TestCase):
    def test_rejects_wrong_reader_owner(self):
        with self.assertRaisesRegex(m.LifecycleRejected,'unrelated'):
            m.stop_old_reader(123,Path('/tmp/read.sock'),is_reader=lambda *_:False,exited=lambda _:False)
    def test_no_reader_killed_when_identifying_socket_is_missing(self):
        with self.assertRaisesRegex(m.LifecycleRejected,'invalid original'):
            m.stop_old_reader(123,Path('relative.sock'))

class BridgeDetachLoopTests(unittest.TestCase):
    def test_sigterm_during_step_cannot_interrupt_pine_commit(self):
        calls=[];stop=[False]
        class Bridge:
            def step(self):
                calls.append('entire_step_completed')
                stop[0]=True
        detached=owner.run_bridge_loop(Bridge(),10000,1,lambda: stop[0],
                                      clock=lambda:1,sleep=lambda _:calls.append('slept'))
        self.assertTrue(detached)
        self.assertEqual(calls,['entire_step_completed'])

    def test_no_more_write_steps_after_detach_requested(self):
        calls=[]
        class Bridge:
            def step(self):calls.append('write')
        detached=owner.run_bridge_loop(Bridge(),10000,1,lambda: True,
                                      clock=lambda:1,sleep=lambda _:None)
        self.assertTrue(detached)
        self.assertEqual(calls,[])

class ExitedReaderCleanupTests(unittest.TestCase):
    def test_already_exited_reader_is_safe(self):
        m.stop_old_reader(123,Path('/tmp/read.sock'),is_reader=lambda *_:False,exited=lambda _:True)
