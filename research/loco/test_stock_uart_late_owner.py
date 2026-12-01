"""A late original 0x10 may only become an opt-in interpreter-mode owner.

These tests use a fake PINE peer and mock original game fingerprint.
They do NOT qualify native PCSX2 resets, IOP code patch races or card data.
"""
# SPDX-License-Identifier: GPL-3.0-only
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from . import stock_uart_bridge_probe as uart
from .pcsx2_iop_execution import IopModeEvidence
from .stock_uart_late_owner import InterpreterLateOwnerBridge
from .stock_uart_tx_budget import REVISION_GUARDS, TxBudgetRejected
from .test_stock_uart_late_observer import FakeReadOnlyPeer


class OwnerFake(FakeReadOnlyPeer):
    def __init__(self, profile='cobra.jp'):
        super().__init__()
        self.profile=profile
        self.patches={addr:original for addr,original,_ in REVISION_GUARDS[profile]}
        self.calls_write=[]
        self.ee={address:0 for address in (
            (0x0059B28C,0x0059B290,0x0059B294) if profile=='cobra.ex'
            else (0x0059B48C,0x0059B490,0x0059B494))}
        self.pid=321

    def connection_snapshot(self):
        return (self.epoch,self.pid)

    def words(self, addresses):
        addresses=tuple(addresses)
        if all(address in self.patches for address in addresses):
            return tuple(self.patches[address] for address in addresses)
        if all(address in self.ee for address in addresses):
            return tuple(self.ee[address] for address in addresses)
        return super().words(addresses)

    def write_words(self, pairs):
        pairs=tuple(pairs)
        if any(address not in self.patches for address,_ in pairs):
            raise AssertionError('unexpected PINE write outside three guarded IOP words')
        for address,value in pairs:
            self.patches[address]=value
        self.calls_write.extend(pairs)


class LateOwnerTests(unittest.TestCase):
    def owner(self,*,profile='cobra.jp',mode='interpreter'):
        peer=OwnerFake(profile)
        bridge=InterpreterLateOwnerBridge(
            peer, MagicMock(), 14, profile_id=profile,
            expected_process_identity=SimpleNamespace(pid=321,start_ticks=900,boot_id='boot'),
            mode_inspector=lambda pid,ticks:IopModeEvidence(mode,'synthetic evidence'))
        return peer,bridge

    def attempt(self,bridge,*,profile='cobra.jp',start_ticks=900):
        with patch('research.loco.stock_uart_late_owner.process_identity',
                   return_value=SimpleNamespace(pid=321,start_ticks=start_ticks,boot_id='boot')),\
             patch('research.loco.stock_uart_late_owner.identify',
                   return_value=SimpleNamespace(id=profile)):
            return bridge.try_attach()

    def test_real_second_retry_only_can_stage_exact_three_word_patch(self):
        p,b=self.owner()
        p.append(uart.INIT)
        self.assertFalse(self.attempt(b))
        self.assertEqual(p.calls_write,[])
        p.append(uart.INIT)
        self.assertTrue(self.attempt(b))
        self.assertEqual(b.tx_cursor,9)
        self.assertEqual(b.late_retry_start,9)
        self.assertEqual(b.initial_pid,321)
        self.assertTrue(b.accepted)
        self.assertEqual(b.tx_budget.verify(p),True)
        self.assertEqual(len(p.calls_write),3)
        self.assertEqual({v&0xffff for _,v in p.calls_write},{96})

    def test_first_original_request_never_triggers_experimental_late_mode(self):
        p,b=self.owner()
        self.assertFalse(self.attempt(b))
        p.append(uart.INIT)
        self.assertFalse(self.attempt(b))
        self.assertFalse(b.accepted)
        self.assertEqual(p.calls_write,[])
        p.append(uart.INIT)
        self.assertTrue(self.attempt(b))
        self.assertEqual(b.tx_cursor,9)

    def test_multi_frame_sampling_is_ambiguous_and_not_patchable(self):
        p,b=self.owner()
        p.append(uart.INIT)
        self.assertFalse(self.attempt(b))
        p.append(uart.INIT*2)
        self.assertFalse(self.attempt(b))
        self.assertFalse(b.accepted)
        self.assertEqual(p.calls_write,[])

    def test_stale_witness_age_is_rejected_before_IOP_patch(self):
        import time
        p,b=self.owner()
        p.append(uart.INIT);self.assertFalse(self.attempt(b))
        p.append(uart.INIT)
        b.witness.clock=lambda:time.monotonic()-2.0
        with self.assertRaisesRegex(uart.BridgeRejected,'stale'):
            self.attempt(b)
        self.assertEqual(p.calls_write,[])
        self.assertFalse(b.accepted)

    def test_recompiler_mode_is_rejected_before_writes(self):
        p,b=self.owner(mode='recompiler')
        p.append(uart.INIT);self.assertFalse(self.attempt(b))
        p.append(uart.INIT)
        with self.assertRaisesRegex(uart.BridgeRejected,'interpreter'):
            self.attempt(b)
        self.assertEqual(p.calls_write,[])
        self.assertFalse(b.accepted)

    def test_unknown_execution_mode_is_rejected(self):
        p,b=self.owner(mode='unverified')
        p.append(uart.INIT);self.assertFalse(self.attempt(b))
        p.append(uart.INIT)
        with self.assertRaisesRegex(uart.BridgeRejected,'interpreter'):
            self.attempt(b)
        self.assertEqual(p.calls_write,[])

    def test_changed_process_starttime_is_rejected_before_guest_writes(self):
        p,b=self.owner()
        p.append(uart.INIT);self.assertFalse(self.attempt(b))
        p.append(uart.INIT)
        with self.assertRaisesRegex(uart.BridgeRejected,'generation'):
            self.attempt(b,start_ticks=901)
        self.assertEqual(p.calls_write,[])

    def test_boot_generation_change_rejected_before_any_write(self):
        p,b=self.owner()
        p.append(uart.INIT);self.assertFalse(self.attempt(b))
        p.append(uart.INIT)
        with patch('research.loco.stock_uart_late_owner.process_identity',
                   return_value=SimpleNamespace(pid=321,start_ticks=900,boot_id='new-boot')):
            with self.assertRaisesRegex(uart.BridgeRejected,'generation'):
                b.try_attach()
        self.assertEqual(p.calls_write,[])

    def test_different_original_game_identity_fails_before_patch(self):
        p,b=self.owner()
        p.append(uart.INIT);self.assertFalse(self.attempt(b))
        p.append(uart.INIT)
        with self.assertRaisesRegex(uart.BridgeRejected,'fingerprint'):
            self.attempt(b,profile='cobra.ex')
        self.assertEqual(p.calls_write,[])

    def test_prior_uart_rx_owner_activity_never_patches(self):
        p,b=self.owner()
        p.append(uart.INIT);self.assertFalse(self.attempt(b))
        p.m['rx_prod']=8
        p.append(uart.INIT)
        with self.assertRaisesRegex(uart.BridgeRejected,'prior UART RX'):
            self.attempt(b)
        self.assertEqual(p.calls_write,[])

    def test_unexpected_original_io_patch_source_refuses_without_writing(self):
        p,b=self.owner()
        p.append(uart.INIT);self.assertFalse(self.attempt(b))
        p.append(uart.INIT)
        addr=next(iter(p.patches))
        p.patches[addr]^=1
        with self.assertRaisesRegex(TxBudgetRejected,'already-modified'):
            self.attempt(b)
        self.assertEqual(p.calls_write,[])

    def test_late_owner_attaches_once_never_replays(self):
        p,b=self.owner()
        p.append(uart.INIT);self.assertFalse(self.attempt(b))
        p.append(uart.INIT)
        self.assertTrue(self.attempt(b))
        with self.assertRaisesRegex(uart.BridgeRejected,'reattach'):
            self.attempt(b)
        self.assertEqual(len(p.calls_write),3)

    def test_unknown_revision_fails_during_construction(self):
        with self.assertRaisesRegex(uart.BridgeRejected,'exact Cobra'):
            InterpreterLateOwnerBridge(
                OwnerFake(), MagicMock(),14,profile_id='other',
                expected_process_identity=SimpleNamespace(pid=321,start_ticks=900,boot_id='boot'))

    def test_missing_verified_generation_fails_before_probe(self):
        with self.assertRaisesRegex(uart.BridgeRejected,'verified process generation'):
            InterpreterLateOwnerBridge(
                OwnerFake(),MagicMock(),14,profile_id='cobra.jp',
                expected_process_identity=SimpleNamespace(pid=321,start_ticks=0,boot_id='boot'))


if __name__ == '__main__':
    unittest.main()
