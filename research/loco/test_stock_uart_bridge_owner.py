# SPDX-License-Identifier: GPL-3.0-only
"""Strict owner-mode regression: parser framing, stale replies, reset and fail-closed behaviors."""
import socket
import struct
import unittest
from unittest.mock import MagicMock, patch

from . import stock_uart_bridge_probe as b
from . import stock_uart_bridge_owner as o


def packet(op=0x10, body=b'\x30\x30\x30'):
    data=bytearray(b'\x02'+bytes([len(body)+3,op])+body+b'\x03\x00')
    crc=0
    for v in data[1:-1]:crc^=v
    data[-1]=crc
    return bytes(data)


class ReplyStreamTests(unittest.TestCase):
    def test_fragmented_data_is_atomic(self):
        s=o.ReplyStream();s.request(b'\x05')
        p=packet();s.receive(p[:3]);self.assertEqual(len(s.frames),0)
        s.receive(p[3:]);self.assertEqual(s.frames.popleft(),p)
    def test_multiple_responses_remain_distinct(self):
        s=o.ReplyStream();s.request(b'\x05');s.request(b'\x05')
        p=packet();s.receive(p+p)
        self.assertEqual(list(s.frames),[p,p])
    def test_orphan_frame_rejected(self):
        s=o.ReplyStream()
        with self.assertRaisesRegex(b.BridgeRejected,'without corresponding'):
            s.receive(packet())
    def test_partial_on_disconnect_rejected(self):
        s=o.ReplyStream();s.request(b'\x05');s.receive(packet()[:2])
        with self.assertRaisesRegex(b.BridgeRejected,'disconnected'):
            s.receive(b'')
    def test_bad_crc_rejected(self):
        s=o.ReplyStream();s.request(b'\x05')
        p=bytearray(packet());p[-1]^=1
        with self.assertRaisesRegex(b.BridgeRejected,'checksum'):
            s.receive(bytes(p))
    def test_ack_is_bound_to_a_command(self):
        s=o.ReplyStream();s.request(packet())
        s.receive(b'\x06');self.assertEqual(list(s.frames),[b'\x06'])
    def test_no_replayed_ack(self):
        s=o.ReplyStream();s.request(packet());s.receive(b'\x06')
        with self.assertRaisesRegex(b.BridgeRejected,'without corresponding'):
            s.receive(b'\x06')
    def test_host_queue_bounded(self):
        s=o.ReplyStream()
        for _ in range(o.MAX_HOST_RESPONSES):s.request(packet())
        with self.assertRaisesRegex(b.BridgeRejected,'outstanding'):
            s.request(packet())


class FakeGuest:
    def __init__(self):
        self.ee=[100,100,o.EE_QUEUE_BUFFER]
        self.global_state=dict(state=0x004E2111, tx_ptr=b.TX_BUF,tx_cap=b.TX_CAP,
                               tx_cons=0,tx_prod=0,rx_ptr=b.RX_BUF,rx_cap=b.RX_CAP,
                               rx_cons=0,rx_prod=0)
        self.writes=[]
        self.link=[3,0x200,0x61]  # native link mode, state, flags
        self.pinned=True
        self.vm_state=0
        self.vm_error=None
    def vm_status(self):
        if self.vm_error is not None:
            raise self.vm_error
        return self.vm_state
    def connection_is_pinned(self,epoch):return self.pinned
    def connection_snapshot(self):return (1,123)
    def words(self,addrs):
        d=dict(zip(o.EE_QUEUE,self.ee));d.update(zip(o.LINK_RESET_WORDS['cobra.ex'],self.link));d.update({b.IOP+a:v for a,v in b.CODE_WORDS.items()});d.update({b.IOP+b.GLOBAL+k:self.global_state[v] for k,v in zip((0,0x10,0x14,0x18,0x1c,0x20,0x24,0x28,0x2c),('state','tx_ptr','tx_cap','tx_cons','tx_prod','rx_ptr','rx_cap','rx_prod','rx_cons'))})
        return [d.get(a,0) for a in addrs]
    def call(self,payload):
        self.writes.append(payload)
        return b''

class LifecycleTests(unittest.TestCase):
    def make_bridge(self):
        peer=FakeGuest();reader=MagicMock()
        bridge=o.OwnerBridge(peer,reader,1)
        bridge.accepted=True
        bridge.initial_pid=123
        bridge.ee_previous=(100,100,0)
        bridge.ee_initialized=True
        bridge.prev_rx=dict(peer.global_state)
        bridge.last_fingerprint=1e20
        bridge.tx_cursor=0
        return bridge,peer,reader
    def test_queue_backpressure_preserves_guest_owner(self):
        obj,p,_=self.make_bridge()
        obj.reply_stream.frames.append(packet())
        obj.reader_reply_wait_since=None
        obj._commit_reply(p.global_state,(120,100,20))
        self.assertEqual(p.writes,[])
        self.assertEqual(len(obj.reply_stream.frames),1)
    def test_identical_eject_status_is_still_delivered_to_the_guest(self):
        # Each status frame answers one guest ENQ. Coalescing is diagnostic
        # only: an identical repeat is counted and still written.
        obj,p,_=self.make_bridge()
        old=packet(0x80,b'\x30\x30\x30')
        obj.last_status_frame=old
        obj.coalesce_status=True
        obj.reply_stream.frames.append(old)
        obj._commit_reply(p.global_state,(100,100,0))
        self.assertEqual(obj.coalesced_replies,1)
        self.assertEqual(len(p.writes),2)
        self.assertFalse(obj.reply_stream.frames)
    def test_new_command_must_clear_duplicate_status_eligibility(self):
        obj,p,r=self.make_bridge()
        previous=packet(0x53,b'\x31\x30\x30')
        obj.coalesce_status=True
        obj.last_status_frame=previous
        obj.pending_tx.extend(packet(0x53,b'\x30\x31\x30'))
        obj.pending_offsets.extend(range(len(obj.pending_tx)))
        obj._validated_outbound()
        self.assertIsNone(obj.last_status_frame)
        self.assertEqual(len(r.sendall.call_args.args[0]),len(packet(0x53,b'\x30\x31\x30')))
    def test_reconstructed_font_forwards_only_verified_original_bytes(self):
        from .test_stock_uart_font_source import glyph
        import time
        obj, p, reader = self.make_bridge()
        complete = glyph(slot=19)
        torn = bytearray(complete)
        torn[29:71] = bytes(42)
        assert not b._packet_ok(torn)
        obj.font_sampler.verified = True
        obj.font_sampler.frames[19] = (complete, time.monotonic())
        obj.pending_tx.extend(torn)
        obj.pending_offsets.extend(range(len(torn)))
        with patch.object(obj, '_reread_tx_offsets', return_value=bytes(torn)):
            obj._validated_outbound()
        self.assertEqual(reader.sendall.call_args.args[0], complete)
        self.assertEqual(obj.font_sampler.recoveries, 1)
        self.assertEqual(obj.sent_packets[0x7a], 1)
        self.assertFalse(obj.pending_tx)
        self.assertEqual(p.writes, [])

    def test_optional_card_trace_shows_only_command_and_status_not_player_data(self):
        obj, peer, reader = self.make_bridge()
        obj.trace_cards = True
        player = b'SENSITIVE-CARD-CONTENTS-' + b'A' * (69-24)
        command = packet(0x33, b'010')
        obj.pending_tx.extend(command)
        obj.pending_offsets.extend(range(len(command)))
        with patch('builtins.print') as log:
            obj._validated_outbound()
            obj.reply_stream.frames.append(packet(0x33, bytes((0x31,0x30,0x33))))
            obj._commit_reply(peer.global_state, (100,100,0))
            obj._trace_card_response(packet(0x33, bytes((0x31,0x30,0x33))))
            obj._trace_card_response(packet(0x33, bytes((0x31,0x31,0x30))+player))
        reader.sendall.assert_called_once_with(command)
        messages = ' '.join(' '.join(map(str, call.args)) for call in log.call_args_list)
        self.assertEqual(messages.count('OWNER_CARD_CMD'), 1)
        self.assertEqual(messages.count('OWNER_CARD_RPS'), 2)
        self.assertIn('op=0x33', messages)
        self.assertIn('R=31', messages)
        self.assertIn('S=33', messages)
        self.assertIn('P=31', messages)
        self.assertNotIn('SENSITIVE-CARD-CONTENTS', messages)
        self.assertNotIn('AAAAAAAAAA', messages)

    def test_printer_diagnostics_exclude_payload_bytes(self):
        obj, peer, reader = self.make_bridge()
        command = packet(0x7C, b'010SENSITIVE-PRINT-CONTENT')
        obj.pending_tx.extend(command)
        obj.pending_offsets.extend(range(len(command)))
        with patch('builtins.print') as log:
            obj._validated_outbound()
            obj.reply_stream.frames.append(packet(0x7C, bytes((0x31, 0x30, 0x33))))
            obj._commit_reply(peer.global_state, (100, 100, 0))
        reader.sendall.assert_called_once_with(command)
        messages = ' '.join(' '.join(map(str, call.args)) for call in log.call_args_list)
        self.assertIn('OWNER_PRINTER_CMD', messages)
        self.assertIn('OWNER_PRINTER_RPS', messages)
        self.assertIn('op=0x7C', messages)
        self.assertIn('R=31', messages)
        self.assertIn('P=30', messages)
        self.assertIn('S=33', messages)
        self.assertNotIn('SENSITIVE-PRINT-CONTENT', messages)

    def test_jp_reconstructed_font_uses_only_verified_jp_cache(self):
        from .test_stock_uart_font_source import glyph
        import time
        obj, _, reader = self.make_bridge()
        obj.profile_id = 'cobra.jp'
        obj.font_sampler = o.FontSampler('cobra.jp')
        original = glyph(slot=9)
        damaged = bytearray(original)
        damaged[24:65] = bytes(41)
        obj.font_sampler.verified = True
        obj.font_sampler.frames[9] = original, time.monotonic()
        obj.pending_tx.extend(damaged)
        obj.pending_offsets.extend(range(len(damaged)))
        with patch.object(obj, '_reread_tx_offsets', return_value=bytes(damaged)):
            obj._validated_outbound()
        self.assertEqual(reader.sendall.call_args.args[0], original)
        self.assertEqual(obj.font_sampler.recoveries, 1)

    def test_unrecovered_corrupt_font_is_never_forwarded_for_nak(self):
        from .test_stock_uart_font_source import glyph
        import time
        obj, peer, reader = self.make_bridge()
        damaged = bytearray(glyph(slot=11))
        damaged[30:68] = bytes(38)
        obj.font_sampler.verified = True
        obj.pending_tx.extend(damaged)
        obj.pending_offsets.extend(range(len(damaged)))
        with patch.object(obj, '_reread_tx_offsets', return_value=bytes(damaged)):
            obj._validated_outbound()
            reader.sendall.assert_not_called()
            self.assertEqual(len(obj.pending_tx), 81)
            obj.invalid_tx_since = time.monotonic() - 1
            obj.last_tx_resample = time.monotonic() - 1
            with self.assertRaisesRegex(b.BridgeRejected, 'did not stabilize'):
                obj._validated_outbound()
        reader.sendall.assert_not_called()
        self.assertEqual(peer.writes, [])

    def test_stale_font_cache_does_not_replace_torn_frame(self):
        from .test_stock_uart_font_source import glyph
        import time
        obj, p, reader = self.make_bridge()
        complete = glyph(slot=19)
        torn = bytearray(complete)
        torn[29:71] = bytes(42)
        obj.font_sampler.verified = True
        obj.font_sampler.frames[19] = (complete, time.monotonic() - 60)
        obj.pending_tx.extend(torn)
        obj.pending_offsets.extend(range(len(torn)))
        with patch.object(obj, '_reread_tx_offsets', return_value=bytes(torn)):
            obj._validated_outbound()
        reader.sendall.assert_not_called()
        self.assertTrue(obj.pending_tx)
        self.assertEqual(obj.font_sampler.recoveries, 0)
        self.assertEqual(p.writes, [])

    def test_coalesce_never_eats_first_status_of_new_command(self):
        obj,p,r=self.make_bridge()
        old=packet(0x53,b'\x31\x30\x30')
        obj.coalesce_status=True
        obj.last_status_frame=old
        command=packet(0x53,b'\x30\x31\x30')
        obj.pending_tx.extend(command)
        obj.pending_offsets.extend(range(len(command)))
        obj._validated_outbound()
        obj.reply_stream.frames.append(old)
        obj._commit_reply(p.global_state,(100,100,0))
        self.assertEqual(obj.coalesced_replies,0)
        self.assertEqual(len(p.writes),2)
    def test_data_readback_never_coalesces(self):
        obj,p,_=self.make_bridge()
        old=packet(0x33,b'\x31\x30\x30'+b'A'*69)
        obj.last_status_frame=old
        obj.coalesce_status=True
        obj.reply_stream.frames.append(old)
        obj._commit_reply(p.global_state,(100,100,0))
        self.assertEqual(obj.coalesced_replies,0)
        self.assertEqual(len(p.writes),2)
    def test_same_process_guest_reset_rejected(self):
        obj,p,_=self.make_bridge()
        obj.ee_previous=(211,201,10)
        p.ee[:2]=[0,0]
        with self.assertRaisesRegex(b.BridgeRejected,'guest reset'):
            obj._verify_guest(p.global_state)
    def test_partial_uart_cursor_reset_rejected_after_resampling(self):
        obj,p,_=self.make_bridge()
        obj.prev_rx.update(rx_prod=44,rx_cons=44)
        p.global_state.update(rx_prod=0,rx_cons=0,tx_prod=100,tx_cons=100)
        for _ in range(3):
            obj._verify_guest(dict(p.global_state))
            self.assertTrue(obj.reinit_pending)
        with self.assertRaisesRegex(b.BridgeRejected,'UART RX cursors'):
            obj._verify_guest(dict(p.global_state))
    def test_reinit_with_fresh_post_reinit_tx_is_classified_at_once(self):
        # JP run jp1: the game had already written its 9-byte 0x10 init from
        # offset 0 when the bridge first saw the zeroed RX cursors.
        obj,p,r=self.make_bridge()
        obj.prev_rx.update(rx_prod=44,rx_cons=44,tx_prod=30,tx_cons=30)
        obj.tx_cursor=30
        p.global_state.update(rx_prod=0,rx_cons=0,tx_prod=9,tx_cons=9)
        with patch('builtins.print'):
            obj._verify_guest(dict(p.global_state))
        self.assertEqual(obj.uart_reinits,1)
        self.assertEqual(obj.tx_cursor,0)
        self.assertFalse(obj.reinit_pending)
    def test_unresolved_reinit_never_samples_the_tx_ring(self):
        obj,p,r=self.make_bridge()
        obj.prev_rx.update(rx_prod=44,rx_cons=44,tx_prod=30,tx_cons=30)
        obj.tx_cursor=30
        obj.last_vm_state=0;obj.last_vm_status_check=1e20
        p.global_state.update(rx_prod=0,rx_cons=0,tx_prod=100,tx_cons=100)
        with patch.object(obj.font_sampler,'sample'):
            obj.step()
        self.assertEqual(obj.tx_cursor,30)
        self.assertFalse(obj.pending_tx)
        r.sendall.assert_not_called()
    def test_replies_owed_for_invalidated_requests_are_drained(self):
        obj,p,r=self.make_bridge()
        obj.reply_stream.request(packet())      # command forwarded pre-reinit
        obj.reply_stream.request(b'\x05')       # and its ENQ
        with patch('builtins.print'):
            obj._invalidate_host_session('uart_reinitialized')
        # The reader's late ACK and status arrive after the new epoch began.
        obj.reply_stream.receive(b'\x06'+packet(0x10,b'\x30\x30\x30'))
        self.assertFalse(obj.reply_stream.frames)
        self.assertEqual(obj.reply_stream.orphans_dropped,2)
        # A new-epoch request/reply pairs normally afterwards.
        obj.reply_stream.request(packet())
        obj.reply_stream.receive(b'\x06')
        self.assertEqual(list(obj.reply_stream.frames),[b'\x06'])
    def test_service_exit_uart_reinit_is_not_a_reset(self):
        # Service Mode exit: InitUART zeroes all four cursors; acuart state,
        # EE reader queue and native link state are preserved (Experiment 4).
        obj,p,_=self.make_bridge()
        obj.prev_rx.update(rx_prod=44,rx_cons=44,tx_prod=30,tx_cons=30)
        obj.tx_cursor=30
        obj.reply_stream.request(packet())
        with patch('builtins.print') as log:
            obj._verify_guest(dict(p.global_state))
        self.assertEqual(obj.uart_reinits,1)
        self.assertEqual(obj.tx_cursor,0)
        self.assertEqual(len(obj.reply_stream.requests),0)
        self.assertTrue(any(c.args and c.args[0]=='OWNER_UART_REINIT' for c in log.call_args_list))
        # The next ordinary sample is not counted again.
        p.global_state.update(tx_prod=9,tx_cons=9)
        obj._verify_guest(dict(p.global_state))
        self.assertEqual(obj.uart_reinits,1)
    def test_real_reset_signals_still_rejected(self):
        for field in ('mode','flags','ee','state_word'):
            with self.subTest(field=field):
                obj,p,_=self.make_bridge()
                obj.prev_rx.update(rx_prod=44,rx_cons=44,tx_prod=30,tx_cons=30)
                if field=='mode':p.link[0]=0
                elif field=='flags':p.link[2]=0
                elif field=='ee':p.ee[:2]=[0,0]
                else:p.global_state['state']=0
                with self.assertRaisesRegex(b.BridgeRejected,'guest reset|unverified Cobra UART'):
                    obj._verify_guest(dict(p.global_state))
    def test_process_lost_rejected(self):
        obj,p,_=self.make_bridge();p.pinned=False
        with self.assertRaisesRegex(b.BridgeRejected,'generation'):
            obj._verify_guest(p.global_state)
    def test_preinit_queue_may_appear_then_initialize(self):
        obj,p,_=self.make_bridge();obj.ee_initialized=False
        p.ee=[0,0,0]
        self.assertEqual(obj._ee_queue(),(0,0,0))
        p.ee=[40,40,o.EE_QUEUE_BUFFER]
        self.assertEqual(obj._ee_queue(),(40,40,0))
        self.assertTrue(obj.ee_initialized)
    def test_guest_queue_layout_rejected(self):
        obj,p,_=self.make_bridge();p.ee[2]^=1
        with self.assertRaisesRegex(b.BridgeRejected,'layout'):
            obj._ee_queue()
    def test_deliver_only_iop_uart_owned_memory(self):
        obj,p,r=self.make_bridge()
        obj.reply_stream.frames.append(b'\x06')
        obj._commit_reply(p.global_state,(100,100,0))
        staged=p.writes
        self.assertEqual(len(staged),2)
        self.assertEqual(staged[0],struct.pack('<BIB',4,b.IOP+b.RX_BUF,6))
        self.assertEqual(staged[1],struct.pack('<BII',6,b.IOP+b.GLOBAL+0x28,1))
        self.assertTrue(all(b'\x90\xb2\x59\x00' not in msg for msg in staged))


class VmShutdownObservationTests(unittest.TestCase):
    def make_active(self):
        peer=FakeGuest()
        obj=o.OwnerBridge(peer,MagicMock(),1)
        obj.accepted=True
        obj.initial_pid=123
        obj.ee_previous=(100,100,0)
        obj.ee_initialized=True
        obj.prev_rx=dict(peer.global_state)
        obj.last_fingerprint=1e20
        obj.tx_cursor=0
        return obj,peer

    def test_shutdown_discards_pending_without_guest_writes(self):
        obj,p=self.make_active()
        obj.reply_stream.request(b'\x05')
        obj.reply_stream.frames.append(packet())
        obj.reply_stream.buf.extend(b'\x02\x06')
        obj.pending_tx.extend(b'\x02\x07')
        obj.pending_offsets.extend([0,1])
        p.vm_state=2
        with self.assertRaisesRegex(b.BridgeRejected,'VM shutdown detected'):
            obj.step()
        self.assertEqual(p.writes,[])
        self.assertFalse(obj.reply_stream.requests)
        self.assertFalse(obj.reply_stream.frames)
        self.assertFalse(obj.reply_stream.buf)
        self.assertFalse(obj.pending_tx)
        self.assertFalse(obj.pending_offsets)

    def test_paused_guest_does_not_receive_uart(self):
        obj,p=self.make_active()
        obj.reply_stream.frames.append(packet())
        p.vm_state=1
        self.assertFalse(obj.step())
        self.assertEqual(p.writes,[])
        self.assertEqual(obj.vm_pauses_observed,1)
        p.vm_state=0
        self.assertTrue(obj._observe_vm(clock=lambda:obj.last_vm_status_check+1))

    def test_missing_vm_status_invalidates_session(self):
        obj,p=self.make_active()
        obj.reply_stream.request(b'\x05')
        p.vm_error=TimeoutError('socket timed out')
        with self.assertRaisesRegex(b.BridgeRejected,'VM status lost'):
            obj.step()
        self.assertEqual(p.writes,[])
        self.assertEqual(obj.vm_shutdown_observed,0)
        self.assertFalse(obj.reply_stream.requests)

    def test_transition_sampling_interval(self):
        obj,p=self.make_active()
        obj._observe_vm(clock=lambda:10)
        p.vm_state=2
        self.assertTrue(obj._observe_vm(clock=lambda:10.01))
        with self.assertRaisesRegex(b.BridgeRejected,'shutdown detected'):
            obj._observe_vm(clock=lambda:10.12)

    def test_unknown_vm_status_fails_closed(self):
        obj,p=self.make_active();p.vm_state=99
        with self.assertRaisesRegex(b.BridgeRejected,'unknown VM status'):
            obj.step()
        self.assertEqual(p.writes,[])

    def test_unattached_offline_wait_does_not_invalidate_future_guest(self):
        p=FakeGuest()
        obj=o.OwnerBridge(p,MagicMock(),1)
        p.vm_state=2
        self.assertFalse(obj.step())
        self.assertEqual(obj.vm_shutdown_observed,0)
        p.vm_state=0
        self.assertTrue(obj._observe_vm(clock=lambda:obj.last_vm_status_check+1))


if __name__=='__main__':unittest.main()
