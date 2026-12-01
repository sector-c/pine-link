# SPDX-License-Identifier: GPL-3.0-only
"""Regression for the pidfd + fresh cooperative detach-ack barrier."""
import json
import os
from pathlib import Path
import signal
import tempfile
import unittest
from unittest.mock import Mock
from . import stop_stock_reader_for_reset as q


class PreResetBarrierTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.log = Path(temp.name) / 'bridge.log'
        self.log.write_text('OWNER_MODE_ATTACH {"pid":333,"io":0}\n')
        self.pine = Path(temp.name) / 'pcsx2.sock'
        self.signals = []

    def pine_factory(self, _):
        peer = Mock()
        peer.info.return_value = (('nm00021','00000000',''),0)
        peer.connection_snapshot.return_value = (1,333)
        return peer

    def args(self, **changes):
        kwargs=dict(bridge_log=self.log,check_pid=lambda _:True,
                    get_ticks=lambda _:1234,
                    pidfd_open=lambda _:os.open(os.devnull,os.O_RDONLY),
                    send_signal=self.signal_and_ack,wait_exit=lambda *a:True,
                    pine_factory=self.pine_factory)
        kwargs.update(changes)
        return kwargs

    def signal_and_ack(self,fd,sig):
        self.signals.append((fd,sig))
        with self.log.open('a') as out:
            out.write(json.dumps({'status':'bridge_detached',
                                  'inherited_host_responses':0,
                                  'emulator_pid':333})+'\n')

    def test_unknown_pid_not_signaled(self):
        with self.assertRaisesRegex(q.DetachRejected,'refusing'):
            q.detach(123,self.pine,**self.args(check_pid=lambda _:False))
        self.assertEqual(self.signals,[])

    def test_real_signal_requires_pidfd_exit(self):
        with self.assertRaisesRegex(q.DetachRejected,'NOT safe'):
            q.detach(123,self.pine,**self.args(wait_exit=lambda *a:False))
        self.assertEqual(len(self.signals),1)
        self.assertEqual(self.signals[0][1],signal.SIGTERM)

    def test_pid_reuse_before_signal_rejected(self):
        calls=iter([1234,9999])
        with self.assertRaisesRegex(q.DetachRejected,'generation changed'):
            q.detach(123,self.pine,**self.args(get_ticks=lambda _:next(calls)))
        self.assertEqual(self.signals,[])

    def test_exit_without_ack_is_not_safe(self):
        with self.assertRaisesRegex(q.DetachRejected,'acknowledgment'):
            q.detach(123,self.pine,**self.args(send_signal=lambda *_:None))

    def test_old_ack_is_not_reusable(self):
        self.signal_and_ack(77,signal.SIGTERM)
        with self.assertRaisesRegex(q.DetachRejected,'acknowledgment'):
            q.detach(123,self.pine,**self.args(send_signal=lambda *_:None))

    def test_refuses_log_replacement(self):
        def replace(fd,sig):
            self.log.unlink()
            self.log.write_text(json.dumps({'status':'bridge_detached',
                             'emulator_pid':333,
                             'inherited_host_responses':0})+'\n')
        with self.assertRaisesRegex(q.DetachRejected,'log replaced'):
            q.detach(123,self.pine,**self.args(send_signal=replace))

    def test_exit_and_fresh_ack_pass(self):
        result=q.detach(123,self.pine,**self.args())
        self.assertEqual(result['status'],'bridge_detached')
        self.assertEqual(result['emulator_pid'],333)
        self.assertEqual(result['vm_reset_permission'],'manual_only')
        self.assertEqual(len(self.signals),1)
        self.assertEqual(self.signals[0][1],signal.SIGTERM)

    def test_pine_pid_must_match_ack(self):
        def other_peer(_):
            peer=self.pine_factory('')
            peer.connection_snapshot.return_value=(1,999)
            return peer
        with self.assertRaisesRegex(q.DetachRejected,'emulator peer'):
            q.detach(123,self.pine,**self.args(pine_factory=other_peer))

    def test_requires_ack_log(self):
        with self.assertRaises(TypeError):
            q.detach(123,self.pine)


if __name__=='__main__':unittest.main()
