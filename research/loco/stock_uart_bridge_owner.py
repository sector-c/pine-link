# SPDX-License-Identifier: GPL-3.0-only
"""Fail-closed, ownership-preserving stock Cobra EX/JP UART qualification bridge.

Requires a disposable *fresh boot* and a verified Cobra-compatible C1231LR
lifecycle model. The model uses authentic reader state and card bytes, without
status-byte overrides or synthetic enquiries. This is research qualification,
not production support for arbitrary games, reset modes or player cards.

Emulator writes are limited to checked IOP UART RX bytes/producer and, for
explicitly authorized Cobra EX reader sessions, three independently verified
IOP TX-code immediate operands. Never writes EE memory, any queue consumer,
PCSX2 executable, or player card files.
"""
import collections
import json
import signal
from pathlib import Path
import socket
import struct
import sys
import time

from . import stock_uart_bridge_probe as b
from .stock_uart_write_source import recover_frame, WRITE_HEADER, WRITE_TOTAL_SIZE
from .stock_uart_font_source import FontSampler
from .stock_uart_tx_budget import IopTxBudget
from .cobra_card_ui import CardUiGate

EE_QUEUE=(0x0059B28C, 0x0059B290, 0x0059B294)
EE_QUEUE_BUFFER=0x00CEDA80  # original EX observed layout
EE_QUEUE_LAYOUTS = {
    "cobra.ex": (EE_QUEUE, EE_QUEUE_BUFFER),
    # JP's gp-relative reader globals sit 0x210 above EX (live: prod/cons at
    # 0x59B49C/0x59B4A0, backing pointer 0x00CEDC80 at 0x59B4A4); only the
    # queue buffer itself moves by 0x200. +0x200 read three zero words, so
    # the EE reset guard and backpressure never engaged on JP.
    "cobra.jp": (tuple(address+0x210 for address in EE_QUEUE), EE_QUEUE_BUFFER+0x200),
}
# Native link context mode/state and transport flags (EE, raw addresses).
# A real guest reset zeroes these; a Service Mode exit UART reinit does not.
LINK_RESET_WORDS = {
    "cobra.ex": (0x0075B970, 0x0075B974, 0x00C741BC),
}
EE_CAP=1000
READBACK_FRAME_MAX=256
MAX_HOST_REPLY_BUFFER=2048
MAX_HOST_RESPONSES=128


class ReplyStream:
    """Preserve one reader response per transmitted request, with framing."""
    def __init__(self, orphaned=0, partial=b''):
        self.buf=bytearray(partial)
        self.frames=collections.deque()
        self.requests=collections.deque()
        # Replies still owed by the reader for requests forwarded in a
        # previous (invalidated) guest UART session. They are drained and
        # dropped, never published into the new session.
        self.orphaned=orphaned
        self.orphans_dropped=0

    def request(self, raw):
        if len(self.requests)>=MAX_HOST_RESPONSES:
            raise b.BridgeRejected('too many outstanding reader requests')
        self.requests.append('enq' if raw==b'\x05' else 'command')

    def receive(self, data):
        if data is None:
            return
        if not data:
            raise b.BridgeRejected('reader disconnected')
        self.buf.extend(data)
        if len(self.buf)>MAX_HOST_REPLY_BUFFER:
            raise b.BridgeRejected('unbounded reader response buffer')
        while self.buf:
            start=self.buf[0]
            if start in (0x06,0x15):
                n=1
            elif start==2:
                if len(self.buf)<2:
                    break
                n=self.buf[1]+2
                if n<8 or n>READBACK_FRAME_MAX:
                    raise b.BridgeRejected('reader reply length invalid')
                if len(self.buf)<n:
                    break
                if not b._packet_ok(self.buf[:n]):
                    raise b.BridgeRejected('reader reply checksum invalid')
            else:
                raise b.BridgeRejected(f'reader reply framing violation: {start:02x}')
            if self.orphaned:
                self.orphaned-=1
                self.orphans_dropped+=1
                del self.buf[:n]
                continue
            if not self.requests:
                raise b.BridgeRejected('reader reply without corresponding request')
            req=self.requests.popleft()
            if (req=='enq') != (start==2):
                if req!='command' or start!=0x15:
                    raise b.BridgeRejected('reader reply/request ordering violation')
            self.frames.append(bytes(self.buf[:n]))
            del self.buf[:n]
            if len(self.frames)>MAX_HOST_RESPONSES:
                raise b.BridgeRejected('reader responses exceed bounded host queue')


class OwnerBridge(b.StockUartBridge):
    def __init__(self, peer, reader, epoch, *, max_ee_backlog=8, max_delay=5, coalesce_status=False,
                 expected_process=None, profile_id='cobra.ex',
                 enable_iop_uart_tx_budget=False, trace_cards=False, ui_insert_dir=None):
        if profile_id not in EE_QUEUE_LAYOUTS:
            raise b.BridgeRejected('unsupported reader writer revision')
        super().__init__(peer,reader,epoch)
        self.profile_id=profile_id
        self.trace_cards=trace_cards is True
        self.card_ui = CardUiGate(profile_id, ui_insert_dir) if ui_insert_dir is not None else None
        self._last_card_rps=None
        self.tx_budget=(IopTxBudget(profile_id) if enable_iop_uart_tx_budget else None)
        self.ee_queue_addresses,self.ee_queue_buffer=EE_QUEUE_LAYOUTS[profile_id]
        # None for Linux SO_PEERCRED; on Windows this is a corroborated TCP
        # observation, NOT a VM-reset lock or an owned emulator lease.
        self.expected_process=expected_process
        self.reply_stream=ReplyStream()
        self.max_ee_backlog=max_ee_backlog
        self.max_delay=max_delay
        self.reader_reply_wait_since=None
        self.ee_previous=None
        self.ee_initialized=False
        self.prev_rx=None
        self.initial_pid=None
        self.last_fingerprint=0.0
        self.last_publish=0.0
        self.terminal_reason=None
        self.font_sampler=FontSampler(profile_id)
        self.sent_packets=collections.Counter()
        self.delivered=collections.Counter()
        self.initial_handshake_logged=False
        self.reset_guard_checks=0
        self.uart_reinits=0
        self.partial_reinit_samples=0
        self.reinit_pending=False
        if profile_id=='cobra.jp':
            from arcade_profiles import JP
            delta=JP.data_delta
            self.link_reset_words=tuple(a+delta for a in LINK_RESET_WORDS['cobra.ex'])
        else:
            self.link_reset_words=LINK_RESET_WORDS['cobra.ex']
        self.status_waits=0
        self.coalesce_status=coalesce_status
        self.last_status_frame=None
        self.coalesced_replies=0
        self.last_owner_report=0.0
        # Best-effort VM observation. It is NOT a fence against a GUI Reset.
        self.vm_status_interval=0.10
        self.last_vm_status_check=0.0
        self.last_vm_state=None
        self.vm_shutdown_observed=0
        self.vm_pauses_observed=0
        # Diagnostic metadata only: never retain card payloads in fault logs.
        self.last_command=None
        self.last_reply_command=None
        self.step_phase='waiting-for-guest'

    def _invalidate_host_session(self, reason):
        """Discard outstanding traffic. Never replay it in a new guest epoch."""
        discarded=dict(requests=len(self.reply_stream.requests),
                       replies=len(self.reply_stream.frames),
                       partial_reply_bytes=len(self.reply_stream.buf),
                       outbound_bytes=len(self.pending_tx))
        # The reader still owes one reply per request already forwarded; drain
        # those (including a partially received one) instead of treating them
        # as unsolicited replies in the new session (JP Service Mode run jp1:
        # 'reader reply without corresponding request' after a reinit).
        if reason=='uart_reinitialized':
            self.reply_stream=ReplyStream(orphaned=len(self.reply_stream.requests),
                                          partial=bytes(self.reply_stream.buf))
        else:
            self.reply_stream=ReplyStream()
        if self.card_ui is not None:
            self.card_ui.reset()
        self.pending_tx.clear()
        self.pending_offsets.clear()
        self.last_status_frame=None
        self.font_sampler.frames.clear()
        print('OWNER_GUEST_SESSION_INVALIDATED',
              json.dumps({'reason':reason,'discarded':discarded,'ts_unix':time.time()},sort_keys=True),
              flush=True)

    def _observe_vm(self, *, clock=time.monotonic):
        """Return False when paused; stop on detected guest shutdown.

        Observational only: VM teardown can race an in-flight PINE write.
        """
        now=clock()
        if self.last_vm_state is not None and now-self.last_vm_status_check<self.vm_status_interval:
            return self.last_vm_state==0
        self.last_vm_status_check=now
        try:
            state=self.peer.vm_status()
        except (OSError,EOFError,RuntimeError,ValueError,TimeoutError) as exc:
            self._invalidate_host_session('vm_status_unverified')
            raise b.BridgeRejected('VM status lost; new guest handshake required') from exc
        if state not in (0,1,2):
            self._invalidate_host_session('vm_status_unknown')
            raise b.BridgeRejected('unknown VM status; guest session invalidated')
        if state!=self.last_vm_state:
            print('OWNER_VM_TRANSITION',json.dumps({
                'from':self.last_vm_state,'to':state,
                'ts_unix':time.time(),'emulator_pid':self.initial_pid,
                'guest_reauthentication_required':state==2,
            },sort_keys=True),flush=True)
            self.last_vm_state=state
            if state==1:self.vm_pauses_observed+=1
        if state==2:
            if not self.accepted:
                # Waiting for a brand-new guest is not a completed session.
                return False
            self.vm_shutdown_observed+=1
            self._invalidate_host_session('vm_shutdown')
            raise b.BridgeRejected('VM shutdown detected; new guest handshake required')
        return state==0

    def _verified_peer_pid(self):
        self._verify_connection()
        if self.expected_process is None:
            snap=self.peer.connection_snapshot()
            if snap is None or snap[0]!=self.epoch or snap[1] is None:
                raise b.BridgeRejected('Linux PINE peer identity unavailable')
            return snap[1]
        observed=self.peer.connection_process_snapshot()
        if (observed is None or observed[0]!=self.epoch or
                observed[1]!=self.expected_process or observed[2] is not False):
            raise b.BridgeRejected('Windows TCP peer process generation unverified')
        return self.expected_process.pid

    def try_attach(self):
        if not super().try_attach():
            return False
        self.initial_pid=self._verified_peer_pid()
        self.ee_previous=self._ee_queue()
        self.prev_rx=b._read_globals(self.peer)
        if self.prev_rx['rx_prod'] != 0 or self.prev_rx['rx_cons'] != 0:
            raise b.BridgeRejected('fresh guest requires empty IOP RX cursors at attach')
        # Verified original IOP code only, one-shot. This is an explicit
        # reader feature, not generic patching from the protocol registry.
        # Never touch the guest if the initial RX state is not fresh.
        if self.tx_budget is not None:
            self.tx_budget.install(self.peer)
            print('OWNER_IOP_TX_BUDGET_INSTALLED',f'profile={self.profile_id}',
                  'limit=255',flush=True)
        self.last_fingerprint=time.monotonic()
        print('OWNER_MODE_ATTACH', json.dumps({'pid':self.initial_pid,
              'ee':self.ee_previous, 'io':self.prev_rx['rx_prod']}),flush=True)
        return True

    def _ee_queue(self):
        prod,cons,backing=self.peer.words(self.ee_queue_addresses)
        if backing==0 and prod==cons==0 and not self.ee_initialized:
            return prod,cons,0
        if backing!=self.ee_queue_buffer or not 0<=prod<EE_CAP or not 0<=cons<EE_CAP:
            raise b.BridgeRejected('unrecognized EE reader queue layout or cursor')
        self.ee_initialized=True
        return prod,cons,(prod-cons)%EE_CAP

    def _verify_guest(self, m):
        self._verify_connection()
        b._check_globals(m)
        now=time.monotonic()
        if now-self.last_fingerprint>=0.25:
            if self._verified_peer_pid()!=self.initial_pid:
                raise b.BridgeRejected('PCSX2 process identity changed')
            b._check_original_code(self.peer)
            if self.tx_budget is not None and self.tx_budget.installed:
                self.tx_budget.verify(self.peer)
            self.last_fingerprint=now
            self.reset_guard_checks+=1
        cur=self._ee_queue()
        if self.ee_previous is not None:
            old=self.ee_previous
            if self.ee_initialized and cur[:2]==(0,0) and old[0]>32 and old[1]>32:
                raise b.BridgeRejected('suspected same-process guest reset: EE queue reset')
            if self.prev_rx is not None and self._uart_cursors_reset(m):
                # Cursors at 0 alone are not a reset. Service Mode exit re-runs
                # the boot reader check, whose InitUART RPC (acUartSetAttr)
                # zeroes all four cursors while the acuart state word (checked
                # by _check_globals above), the EE reader queue and the native
                # link state are preserved. A real guest reset zeroes the EE
                # queue, link mode/state and flags, and drops the state word.
                if not all(m[k]==0 for k in ('tx_prod','tx_cons','rx_prod','rx_cons')):
                    if m['tx_cons']<=m['tx_prod']<=32:
                        # acUartSetAttr zeroes all four cursors with interrupts
                        # suspended, so small TX indices here are the game's
                        # fresh post-reinit traffic (its next 0x10 init), not a
                        # torn reset. Classify now: resampling let the TX
                        # sampler read across the epoch boundary from the old
                        # cursor and forward that request to the reader.
                        self._classify_uart_reinit(old,cur)
                        self.partial_reinit_samples=0
                        self.ee_previous=cur
                        self.prev_rx=m
                        return cur
                    # Cursor zeroing is in progress or ambiguous; resample.
                    self.reinit_pending=True
                    self.partial_reinit_samples+=1
                    if self.partial_reinit_samples>3:
                        raise b.BridgeRejected('suspected same-process guest reset: UART RX cursors reset')
                    return cur
                self._classify_uart_reinit(old,cur)
        self.partial_reinit_samples=0
        self.reinit_pending=False
        self.ee_previous=cur
        self.prev_rx=m
        return cur

    def _uart_cursors_reset(self, m):
        prev=self.prev_rx
        # The bridge itself is the only RX producer, so rx_prod returning to
        # 0 without our own write (or a large step back) is a reinit/reset.
        return (m['rx_prod']==0 and m['rx_cons']==0 and
                (prev['rx_prod']>16 and prev['rx_cons']>16 or
                 (prev['rx_prod'],prev['tx_prod'])!=(0,0) and m['tx_prod']==0 and m['tx_cons']==0))

    def _classify_uart_reinit(self, old_ee, cur_ee):
        if self.ee_initialized and cur_ee[:2]==(0,0) and old_ee[:2]!=(0,0):
            raise b.BridgeRejected('suspected same-process guest reset: EE queue reset')
        mode,state,flags=self.peer.words(self.link_reset_words)
        if mode==0 or flags==0:
            raise b.BridgeRejected('suspected same-process guest reset: link state cleared')
        # Legitimate peripheral reinitialization. Discard host traffic that
        # belonged to the old UART session; never replay it. The game sends a
        # fresh reader init next, and the reader model answers it.
        self.uart_reinits+=1
        self.tx_cursor=0
        self._invalidate_host_session('uart_reinitialized')
        print('OWNER_UART_REINIT',json.dumps({'count':self.uart_reinits,
              'ee':list(cur_ee),'link_mode':mode,'link_flags':flags,
              'ts_unix':time.time()},sort_keys=True),flush=True)

    def _validated_outbound(self):
        while self.pending_tx:
            first=self.pending_tx[0]
            if first==5:
                frame=b'\x05';length=1
            elif first==2:
                if len(self.pending_tx)<2:return
                length=self.pending_tx[1]+2
                if not 8<=length<=b.TX_CAP:
                    raise b.BridgeRejected('invalid outbound packet length')
                if len(self.pending_tx)<length:return
                frame=bytes(self.pending_tx[:length])
                if not b._packet_ok(frame):
                    now=time.monotonic()
                    if now-self.last_tx_resample<0.004:return
                    self.last_tx_resample=now
                    recovered=self._reread_tx_offsets(self.pending_offsets[:length])
                    if not b._packet_ok(recovered) or recovered[:9]!=frame[:9]:
                        candidate=None
                        if length==WRITE_TOTAL_SIZE and frame[:9]==WRITE_HEADER:
                            result=recover_frame(self.peer,frame,profile_id=self.profile_id)
                            if result is not None:
                                candidate=result[0]
                        if candidate is None and length==81 and frame[:6]==bytes.fromhex('024f7a000000'):
                            candidate=self.font_sampler.recover(frame,now=now)
                        if candidate is None:
                            if self.invalid_tx_since is None:self.invalid_tx_since=now
                            # A torn font packet must NOT be forwarded to
                            # induce a speculative NAK. The game can treat a
                            # rejected upload as a fatal printer failure. Wait
                            # for a checked staged frame, or fail closed.
                            if now-self.invalid_tx_since>0.4:
                                raise b.BridgeRejected('TX packet did not stabilize; no opaque card data forwarded')
                            return
                        recovered=candidate
                        if frame[2]==0x53:
                            print('OWNER_AUTHENTICATED_53',len(frame),flush=True)
                        elif frame[2]==0x7a:
                            print('OWNER_FONT_7A_RECOVERED',frame[6],flush=True)
                    frame=recovered
                if not b._packet_ok(frame):
                    raise b.BridgeRejected('TX packet bad checksum')
            else:
                raise b.BridgeRejected('invalid outbound UART stream')
            if len(frame)>1:
                self.last_command=frame[2]
                if self.card_ui is not None:
                    self.card_ui.reset()
                if frame[2] in (0x7B, 0x7C, 0x7D, 0x7E):
                    print('OWNER_PRINTER_CMD',
                          f'profile={self.profile_id}',
                          f'op=0x{frame[2]:02X}',
                          f'bytes={len(frame)}', flush=True)
            self.reader.sendall(frame)
            if self.trace_cards and len(frame)>1 and frame[2] in (0x10,0x33,0xB0,0x53,0x80):
                # Command number and wire length only. Never print track,
                # font, nickname or print-source bytes.
                print('OWNER_CARD_CMD',f'profile={self.profile_id}',
                      f'op=0x{frame[2]:02X}',f'bytes={len(frame)}',flush=True)
                self._last_card_rps=None
            self.reply_stream.request(frame)
            if len(frame)>1:
                self.last_status_frame=None
                self.sent_packets[frame[2]]+=1
            del self.pending_tx[:length]
            del self.pending_offsets[:length]
            self.invalid_tx_since=None

    def _drain_reader(self):
        try:
            response=self.reader.recv(4096)
        except BlockingIOError:
            return
        self.reply_stream.receive(response)

    def _trace_card_response(self, frame):
        # Called only AFTER a frame was actually published into the guest RX
        # ring. Repeated polls are coalesced in diagnostics, never on the wire.
        if not self.trace_cards or len(frame)<8 or frame[0]!=2 or frame[2] not in (0x10,0x33,0xB0,0x53,0x80):
            return
        current=(frame[2],frame[3],frame[4],frame[5])
        if current==self._last_card_rps:
            return
        self._last_card_rps=current
        print('OWNER_CARD_RPS',f'profile={self.profile_id}',
              f'op=0x{current[0]:02X}',f'R={current[1]:02X}',
              f'P={current[2]:02X}',f'S={current[3]:02X}',flush=True)

    def _commit_reply(self, m, ee):
        if not self.reply_stream.frames:
            self.reader_reply_wait_since=None
            return
        current=self.reply_stream.frames[0]
        if (self.coalesce_status and current==self.last_status_frame and
                len(current)==8 and current[0]==2 and
                current[2] in (0x53,0x80) and current[5] in (0x30,0x33)):
            # Count the repeat for diagnostics only. Every reply answers one
            # guest ENQ: dropping it left that ENQ unanswered, and Cobra then
            # waited ~1 s and re-polled (EX game-end eject, run ex2 wire.txt).
            self.coalesced_replies+=1
        now=time.monotonic()
        if self.reader_reply_wait_since is None:
            self.reader_reply_wait_since=now
        if now-self.reader_reply_wait_since>self.max_delay:
            raise b.BridgeRejected(f'reader reply blocked by guest-owned EE queue: {ee}')
        if ee[2]>self.max_ee_backlog:
            self.status_waits+=1
            if now-self.last_owner_report>0.5:
                self.last_owner_report=now
                print('OWNER_BACKPRESSURE',ee,'pending',len(self.reply_stream.frames),flush=True)
            return
        if now-self.last_publish<0.012:
            return
        frame=self.reply_stream.frames[0]
        prod=m['rx_prod'];cons=m['rx_cons']
        if len(frame)>(cons-prod-1)%b.RX_CAP:
            return
        # Independently recheck the Windows observed TCP peer immediately
        # before guest writes; process-PID continuity alone is insufficient.
        self._verified_peer_pid()
        b._send_all(self.peer,((b.IOP+b.RX_BUF+(prod+j)%b.RX_CAP,byte)
                   for j,byte in enumerate(frame)))
        after=b._read_globals(self.peer)
        b._check_globals(after)
        self._verified_peer_pid()
        self._verify_guest(after)
        if after['rx_prod']!=prod or (after['rx_cons']-prod-1)%b.RX_CAP<len(frame):
            raise b.BridgeRejected('IOP RX capacity or ownership changed before publish')
        self.peer.call(struct.pack('<BII',6,b.IOP+b.GLOBAL+0x28,(prod+len(frame))%b.RX_CAP))
        self.reply_stream.frames.popleft()
        self.rx_bytes+=len(frame)
        self.rx_batches+=1
        self.last_publish=now
        self.reader_reply_wait_since=None
        if frame[0]==2:
            self._trace_card_response(frame)
            if self.card_ui is not None and frame[2] == self.last_command:
                self.card_ui.delivered(frame)
            self.last_reply_command=frame[2]
            if frame[2] in (0x7B, 0x7C, 0x7D, 0x7E) and len(frame)>=8:
                # Status/command metadata only. Never dump text, fonts or
                # magnetic card data into the console diagnostics.
                print('OWNER_PRINTER_RPS',
                      f'profile={self.profile_id}',
                      f'op=0x{frame[2]:02X}',
                      f'R={frame[3]:02X}', f'P={frame[4]:02X}',
                      f'S={frame[5]:02X}', flush=True)
            self.delivered[frame[2]]+=1
            self.last_status_frame=frame if len(frame)==8 else None

            if (not self.initial_handshake_logged and frame == bytes.fromhex('0206103030300325')
                    and self.sent_packets[0x10] > 0):
                self.initial_handshake_logged=True
                print(f'OWNER_READER_HANDSHAKE verified {self.profile_id}',flush=True)

    def step(self):
        # No guest UART accesses while paused or after observed shutdown.
        self.step_phase='observe-vm'
        if not self._observe_vm():
            if self.card_ui is not None:
                self.card_ui.released = False
            return False
        self._verify_connection()
        if not self.accepted:
            self.step_phase='attach-guest'
            return self.try_attach()
        self.step_phase='verify-guest'
        m=b._read_globals(self.peer)
        ee=self._verify_guest(m)
        # Sample the verified EE constructor buffer BEFORE inspecting the
        # asynchronously overwritten IOP TX ring. No second PINE connection.
        self.step_phase='sample-printer-font'
        self.font_sampler.sample(self.peer)
        self.step_phase='sample-tx'
        if self.reinit_pending:
            # Never read the TX ring while the UART epoch is unresolved.
            return True
        distance=(m['tx_prod']-self.tx_cursor)%b.TX_CAP
        if distance>224:
            raise b.BridgeRejected('IOP TX ring overrun/ambiguous cursor epoch')
        if distance:
            offsets=[(self.tx_cursor+i)%b.TX_CAP for i in range(distance)]
            readwords=sorted(set(o & ~3 for o in offsets))
            wordvalues=self.peer.words(b.IOP+b.TX_BUF+o for o in readwords)
            raw=dict(zip(readwords,wordvalues))
            data=bytes((raw[o & ~3]>>(8*(o&3))) & 255 for o in offsets)
            self.pending_tx.extend(data)
            self.pending_offsets.extend(offsets)
            if len(self.pending_tx)>b.TX_CAP*2:
                raise b.BridgeRejected('host UART outbound backlog exceeded cap')
            self.tx_cursor=m['tx_prod']
            self.tx_bytes+=len(data)
            self.tx_batches+=1
        self.step_phase='forward-command'
        self._validated_outbound()
        self.step_phase='receive-reader-reply'
        self._drain_reader()
        self.step_phase='publish-reader-reply'
        self._commit_reply(m,ee)
        if self.card_ui is not None:
            self.card_ui.poll(self.peer)
        self.step_phase='idle'
        return True

    def summary(self):
        return {'mode':'ownership_preserving_research','ee_consumer_writes':0,
                'reader_status_overrides':0,'synthetic_reader_enquiries':0,
                'emulator_pid':self.initial_pid,
                'host_backpressure_waits':self.status_waits,
                'coalesced_identical_statuses':self.coalesced_replies,
                'guest_guard_checks':self.reset_guard_checks,
                'uart_reinits':self.uart_reinits,
                'pine_iop_tx_budget_installed':bool(
                    self.tx_budget is not None and self.tx_budget.installed),
                'vm_shutdown_observed':self.vm_shutdown_observed,
                'vm_pauses_observed':self.vm_pauses_observed,
                'tx_bytes':self.tx_bytes, 'rx_bytes':self.rx_bytes,
                'font_captures':self.font_sampler.captures,
                'font_recoveries':self.font_sampler.recoveries,
                'commands':dict(self.sent_packets),'responses':dict(self.delivered),
                'font_packets_cached':self.font_sampler.captures,
                'font_packets_recovered':self.font_sampler.recoveries,
                'card_RW_qualified':False}


def cooperative_stop_requested(stop_flag, stop_file=None):
    """Observe a private Windows detach request only at bridge-step boundaries."""
    return bool(stop_flag or (stop_file is not None and stop_file.exists()))


def run_bridge_loop(bridge, end, poll_ms, stop_requested, *,
                    clock=time.monotonic, sleep=time.sleep):
    """SIGTERM only requests a stop; never interrupts an in-flight PINE step."""
    while clock()<end:
        if stop_requested():
            return True
        bridge.step()
        if stop_requested():
            return True
        sleep(poll_ms/1000)
    return bool(stop_requested())


def main(argv=None):
    import argparse
    from platforms.timer_resolution import request_1ms_timer
    request_1ms_timer()   # Windows: poll waits of 1 ms, not the 15.6 ms tick
    from pine_sol import Pine
    from arcade_profiles import identify
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--pine',required=True)
    p.add_argument('--reader-socket')
    p.add_argument('--reader-tcp-port',type=int,help='private localhost reader port on Windows')
    p.add_argument('--reader-auth-file',type=Path,help='private reader session token on Windows')
    p.add_argument('--profile-id',required=False,default='cobra.ex',choices=tuple(EE_QUEUE_LAYOUTS))
    p.add_argument('--seconds',type=float,default=240)
    p.add_argument('--expected-pid',type=int,help='verified Windows PINE TCP peer PID')
    p.add_argument('--expected-start-ticks',type=int,help='Windows process creation FILETIME')
    p.add_argument('--stop-file',type=Path,help='private cooperative Windows detach request file')
    p.add_argument('--supervised',action='store_true',
                   help='run until cooperative detach; only with experimental opt-in')
    p.add_argument('--poll-ms',type=float,default=1.0)
    p.add_argument('--max-ee-backlog',type=int,default=8)
    p.add_argument('--max-delay',type=float,default=5.0)
    p.add_argument('--disposable-guest-writes',action='store_true')
    p.add_argument('--coalesce-identical-status',action='store_true')
    p.add_argument('--ui-insert-dir', type=Path, help='private session UI shot mailbox')
    p.add_argument('--trace-cards',action='store_true',
                   help='print only card command IDs and R/P/S transitions, no card bytes')
    a=p.parse_args(argv)
    windows = sys.platform == 'win32'
    reader_tcp = a.reader_tcp_port is not None
    if reader_tcp:
        if (not windows or a.reader_socket is not None or
                not 1 <= a.reader_tcp_port <= 65535 or a.reader_auth_file is None or
                not a.reader_auth_file.is_absolute()):
            p.error('reader loopback TCP requires Windows and an absolute auth file')
    elif a.reader_socket is None or a.reader_auth_file is not None:
        p.error('reader Unix socket or authenticated Windows TCP endpoint required')
    if windows:
        if (a.expected_pid is None or a.expected_start_ticks is None or
                a.expected_pid<=0 or a.expected_start_ticks<=0 or
                a.stop_file is None or not a.stop_file.is_absolute() or
                not a.pine.isdecimal() or not 1<=int(a.pine)<=65535):
            p.error('Windows reader requires verified TCP peer generation and private stop file')
        from platforms.process import ProcessIdentity
        expected_process=ProcessIdentity(a.expected_pid,a.expected_start_ticks,'windows-filetime')
    else:
        if (a.expected_pid is not None or a.expected_start_ticks is not None or
                a.stop_file is not None):
            p.error('Windows peer/stop arguments are not valid on Linux')
        expected_process=None
    if (not a.disposable_guest_writes or (not a.supervised and not 1<=a.seconds<=600) or
            not .5<=a.poll_ms<=20 or not 0<=a.max_ee_backlog<=128 or
            not 0.2<=a.max_delay<=30 or
            (not windows and not Path(a.pine).is_absolute()) or
            (not reader_tcp and not Path(a.reader_socket).is_absolute())):
        p.error('requires explicit disposable opt-in, absolute sockets and bounded timing')
    stop_requested=False
    def request_detach(signum, frame):
        nonlocal stop_requested
        stop_requested=True
    previous_sigterm=signal.signal(signal.SIGTERM,request_detach)
    def detach_requested():
        return cooperative_stop_requested(stop_requested, a.stop_file if windows else None)
    c=Pine(a.pine)
    r=None
    try:
        if reader_tcp:
            from adapters.reader.loopback import connect_reader
            r=connect_reader(a.reader_tcp_port, a.reader_auth_file)
        else:
            r=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
            r.connect(a.reader_socket)
            r.setblocking(False)
        end=float('inf') if a.supervised else time.monotonic()+a.seconds
        while time.monotonic()<end and not detach_requested():
            try:
                ident=identify(c)
                if ident.id==a.profile_id:break
                raise b.BridgeRejected('reader profile differs from verified guest revision')
            except (OSError,EOFError,RuntimeError):
                time.sleep(0.1)
        else:
            if detach_requested():
                print(json.dumps({'status':'bridge_detached','phase':'pre_attach',
                                  'inherited_host_responses':0,'emulator_pid':None}),flush=True)
                return 0
            raise b.BridgeRejected('game identity not found')
        snap=c.connection_process_snapshot() if windows else c.connection_snapshot()
        if snap is None or (windows and snap[1]!=expected_process) or (
                not windows and snap[1] is None):
            raise b.BridgeRejected('PINE peer generation unavailable or incorrect')
        c.pin_connection(snap[0])
        bridge=OwnerBridge(c,r,snap[0],max_ee_backlog=a.max_ee_backlog,
                           max_delay=a.max_delay,coalesce_status=a.coalesce_identical_status,
                           expected_process=expected_process,profile_id=a.profile_id,
                           enable_iop_uart_tx_budget=(a.disposable_guest_writes and
                                                      a.profile_id in ('cobra.ex','cobra.jp')),
                            trace_cards=a.trace_cards,
                            ui_insert_dir=a.ui_insert_dir)
        detached=run_bridge_loop(bridge,end,a.poll_ms,detach_requested)
        print(json.dumps({'status':'bridge_detached' if detached else 'bridge_expired',
                          'inherited_host_responses':0,
                          'pending_reader_frames_discarded':len(bridge.reply_stream.frames),
                          'pending_requests_discarded':len(bridge.reply_stream.requests),
                          **bridge.summary()},sort_keys=True),flush=True)
        return 0
    except (OSError,EOFError,ValueError,RuntimeError) as error:
        print(json.dumps({'status':'fail_closed','reason':str(error)}),flush=True)
        return 2
    finally:
        if r is not None:
            r.close()
        c.close()
        signal.signal(signal.SIGTERM,previous_sigterm)

if __name__=='__main__':
    raise SystemExit(main())
