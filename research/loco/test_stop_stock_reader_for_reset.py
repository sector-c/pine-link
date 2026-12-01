# SPDX-License-Identifier: GPL-3.0-only
"""Pre-reset detach must reject non-owned processes and timeouts."""
import signal
import unittest
from unittest.mock import patch
from . import stop_stock_reader_for_reset as q

class PreResetBarrierTests(unittest.TestCase):
    def test_wrong_pid_never_signaled(self):
        signals=[]
        with self.assertRaisesRegex(RuntimeError,'refusing'):
            q.detach(123,'/tmp/test',check_pid=lambda _:False,sender=lambda *x:signals.append(x))
        self.assertEqual(signals,[])
    def test_waits_for_process_exit_before_saying_safe(self):
        signals=[];probes=[]
        def probe(pid):
            probes.append(pid)
            return len(probes)<4
        with patch.object(q,'Pine') as peer:
            peer.return_value.info.return_value=(('cobra', 'x',''),0)
            result=q.detach(123,'/tmp/test',check_pid=probe,
                            sender=lambda *x:signals.append(x),sleeper=lambda _:None)
        self.assertEqual(signals,[(123,signal.SIGTERM)])
        self.assertTrue(result['emulator_pine_responsive'])
        self.assertGreaterEqual(len(probes),4)
    def test_pidfd_refuses_reused_bridge_identity(self):
        checks=iter([True, False])
        with patch.object(q.os,'pidfd_open',return_value=77), \
             patch.object(q.signal,'pidfd_send_signal') as send, \
             patch.object(q.os,'close'):
            with self.assertRaisesRegex(RuntimeError,'identity changed'):
                q.detach(123,'/tmp/test',check_pid=lambda _:next(checks))
            send.assert_not_called()

    def test_pidfd_binds_signal_to_original_bridge(self):
        checks=iter([True, True, False, False])
        with patch.object(q.os,'pidfd_open',return_value=77), \
             patch.object(q.signal,'pidfd_send_signal') as send, \
             patch.object(q.os,'close'), patch.object(q,'Pine') as peer:
            peer.return_value.info.return_value=(('cobra','',''),0)
            result=q.detach(123,'/tmp/test',check_pid=lambda _:next(checks),
                            sleeper=lambda _:None)
        send.assert_called_once_with(77,signal.SIGTERM)
        self.assertEqual(result['status'],'bridge_detached')

    def test_timeout_does_not_claim_reset_safe(self):
        now=[0]
        def clock():now[0]+=1;return now[0]
        with self.assertRaisesRegex(RuntimeError,'NOT safe'):
            q.detach(123,'/tmp/test',check_pid=lambda _:True,
                    sender=lambda *_:None,sleeper=lambda _:None,clock=clock,timeout=1)

if __name__=='__main__':unittest.main()
