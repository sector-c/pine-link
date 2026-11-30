# SPDX-License-Identifier: GPL-3.0-only
"""Experimental stock-PCXS2x6 Cobra UART bridge through original IOP RAM rings.

The PCSX2x6 executable and all guest instructions stay unmodified.
EXPERIMENTAL: accepts only the precise, observed v0.2.22 EX/JP IOP layout.
The original UART ring is *not* an official external transport. A same-PID
reset cannot yet be reliably detected, so use only a disposable game profile.
"""
import argparse
import json
import os
from pathlib import Path
import socket
import struct
import sys
import time

IOP = 0xBC000000
GLOBAL = 0x05FF40
TX_BUF = 0x05B400
RX_BUF = 0x05B500
TX_CAP = 256
RX_CAP = 512

# Verified against independent stock Cobra EX/JP IOP snapshots.
# Addresses are revision-specific: do not silently fall back to another layout.
CODE_WORDS = {
    0x05F270: 0x3C140006, # acUartRead loads global base 0x00060000
    0x05F274: 0x2694FF40, # + signed -0xc0 = 0x5ff40
    0x05F2DC: 0x8ED30008, # load RX producer
    0x05F2E0: 0x8ED0000C, # load RX consumer
    0x05F3AC: 0xAED0000C, # store advanced RX consumer
}
INIT = bytes.fromhex("020710000000310325")


class BridgeRejected(RuntimeError):
    pass


def _read_globals(peer):
    values = peer.words(IOP + GLOBAL + offset for offset in
                       (0, 0x10, 0x14, 0x18, 0x1C, 0x20, 0x24, 0x28, 0x2C))
    if len(values) != 9:
        raise BridgeRejected("short UART global snapshot")
    names=("state","tx_ptr","tx_cap","tx_cons","tx_prod","rx_ptr","rx_cap","rx_prod","rx_cons")
    return dict(zip(names,values))


def _check_globals(m):
    if (m['state'],m['tx_ptr'],m['tx_cap'],m['rx_ptr'],m['rx_cap']) != (
            0x004E2111,TX_BUF,TX_CAP,RX_BUF,RX_CAP):
        raise BridgeRejected("unverified stock Cobra UART global structure")
    if not 0<=m['tx_prod']<TX_CAP or not 0<=m['tx_cons']<TX_CAP:
        raise BridgeRejected("invalid TX cursors")
    if not 0<=m['rx_prod']<RX_CAP or not 0<=m['rx_cons']<RX_CAP:
        raise BridgeRejected("invalid RX cursors")


def _check_original_code(peer):
    addresses = [IOP + offset for offset in CODE_WORDS]
    actual = peer.words(addresses)
    if len(actual) != len(addresses) or dict(zip(CODE_WORDS,actual)) != CODE_WORDS:
        raise BridgeRejected("original acUartRead opcode fingerprint does not match")


def _send_all(peer, addresses_and_values):
    """Batch Write8 commands, but do not publish the ring cursor yet."""
    items=tuple(addresses_and_values)
    for off in range(0,len(items),100):
        batch=items[off:off+100]
        payload=b''.join(struct.pack('<BIB',4,address,value) for address,value in batch)
        if peer.call(payload):
            raise BridgeRejected("unexpected batched Write8 reply")


class StockUartBridge:
    """One pinned PINE process, one already-started external Sanwa reader socket."""
    def __init__(self, peer, reader, epoch):
        self.peer=peer
        self.reader=reader
        self.epoch=epoch
        self.tx_cursor=None
        self.accepted=False
        self.tx_bytes=0
        self.rx_bytes=0
        self.tx_batches=0
        self.rx_batches=0

    def _verify_connection(self):
        if not self.peer.connection_is_pinned(self.epoch):
            raise BridgeRejected("PINE peer generation changed")

    def try_attach(self):
        """Return False during initial boot, reject unknown layouts."""
        self._verify_connection()
        try:
            m=_read_globals(self.peer)
        except RuntimeError:
            return False
        if m['state'] != 0x004E2111:
            return False
        _check_globals(m)
        _check_original_code(self.peer)
        txpos=m['tx_prod']
        if txpos==0:
            self.tx_cursor=0
        elif txpos==len(INIT):
            initial=struct.pack('<3I',*self.peer.words([IOP+TX_BUF+i for i in (0,4,8)]))[:len(INIT)]
            if initial!=INIT:
                raise BridgeRejected("unverified first pending UART command")
            self.tx_cursor=0
        else:
            raise BridgeRejected("reader started too late; restart disposable emulator")
        self.accepted=True
        return True

    def step(self):
        self._verify_connection()
        if not self.accepted:
            return self.try_attach()
        m=_read_globals(self.peer)
        _check_globals(m)
        distance=(m['tx_prod']-self.tx_cursor)%TX_CAP
        if distance>224:
            raise BridgeRejected("TX advanced beyond bounded single-cycle window")
        if distance:
            # Read only new words, not all 256 bytes. Stock PINE reads are
            # serialized guest accesses; a full-ring scan can last long enough
            # for the game to overwrite older bytes mid-sample.
            offsets=[(self.tx_cursor+i)%TX_CAP for i in range(distance)]
            word_offsets=sorted(set(offset & ~3 for offset in offsets))
            word_values=self.peer.words(IOP+TX_BUF+offset for offset in word_offsets)
            if len(word_values)!=len(word_offsets):
                raise BridgeRejected("short TX ring read")
            raw=dict(zip(word_offsets,word_values))
            data=bytes((raw[offset & ~3] >> (8*(offset & 3))) & 255
                       for offset in offsets)
            self.reader.sendall(data)
            self.tx_cursor=m['tx_prod']
            self.tx_bytes+=len(data)
            self.tx_batches+=1
        try:
            response=self.reader.recv(4096)
        except BlockingIOError:
            response=None
        if response == b'':
            raise BridgeRejected('external reader disconnected')
        if response:
            if len(response)>RX_CAP-1:
                raise BridgeRejected("oversize reader reply")
            prod,cons=self.peer.words((IOP+GLOBAL+0x28,IOP+GLOBAL+0x2C))
            available=(cons-prod-1)%RX_CAP
            if len(response)>available:
                raise BridgeRejected("RX ring full; refusing to drop or replay card bytes")
            _send_all(self.peer,((IOP+RX_BUF+(prod+j)%RX_CAP,byte)
                                 for j,byte in enumerate(response)))
            # Publish with one Write32, only after every byte was staged.
            after=_read_globals(self.peer)
            _check_globals(after)
            self._verify_connection()
            if after['rx_prod']!=prod or (after['rx_cons']-prod-1)%RX_CAP<len(response):
                raise BridgeRejected("RX ownership/capacity changed during publish")
            self.peer.call(struct.pack('<BII',6,IOP+GLOBAL+0x28,(prod+len(response))%RX_CAP))
            self.rx_bytes+=len(response)
            self.rx_batches+=1
        return True

    def summary(self):
        return {'tx_bytes':self.tx_bytes,'rx_bytes':self.rx_bytes,
                'tx_batches':self.tx_batches,'rx_batches':self.rx_batches,
                'guest_instruction_patch':False,'emulator_binary_patch':False,
                'stock_uart_ring_experimental':True,
                'in_game_card_test_passed':False}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pine',required=True,help='Unix socket from running PCSX2x6')
    parser.add_argument('--reader-socket',required=True,help='existing PiNE.READER socket to YACardEmu')
    parser.add_argument('--experimental-guest-writes',action='store_true',
                        help='required: write only original IOP UART RX ring data and producer counter')
    parser.add_argument('--seconds',type=float,default=90)
    parser.add_argument('--poll-ms',type=float,default=5)
    args=parser.parse_args(argv)
    if sys.platform!='linux' or not Path(args.pine).is_absolute() or not Path(args.reader_socket).is_absolute():
        parser.error('Linux absolute local Unix sockets are required')
    if not args.experimental_guest_writes:
        parser.error('explicit --experimental-guest-writes required')
    if not 1<=args.seconds<=600 or not 1<=args.poll_ms<=100:
        parser.error('seconds 1..600 and poll-ms 1..100 required')
    from pine_sol import Pine
    from arcade_profiles import identify
    client=Pine(args.pine)
    reader=None
    try:
        reader=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        reader.connect(args.reader_socket)
        reader.setblocking(False)
        deadline=time.monotonic()+args.seconds
        identity=None
        while time.monotonic()<deadline:
            try:
                identity=identify(client)
            except (OSError,EOFError,RuntimeError,ValueError):
                time.sleep(.05)
                continue
            if identity.id in ('cobra.ex','cobra.jp'):
                break
            raise BridgeRejected('unsupported arcade game')
        else:
            raise BridgeRejected('supported Cobra executable was not detected')
        ev=client.connection_snapshot()
        if ev is None or ev[1] is None:
            raise BridgeRejected('Unix PINE peer PID required')
        client.pin_connection(ev[0])
        bridge=StockUartBridge(client,reader,ev[0])
        print(json.dumps({'mode':'experimental','profile':identity.id,
                          'warning':'stock IOP ring layout is not a stable public API',
                          'guest_code_changes':False}),flush=True)
        while time.monotonic()<deadline:
            bridge.step()
            time.sleep(args.poll_ms/1000.0)
        print(json.dumps(bridge.summary(),sort_keys=True),flush=True)
        return 0
    except (OSError,EOFError,RuntimeError,ValueError) as exc:
        print(json.dumps({'state':'unqualified','reason':str(exc),
                          'game_read_write_qualified':False}),file=sys.stderr,flush=True)
        return 2
    finally:
        if reader:reader.close()
        client.close()


if __name__=='__main__':
    raise SystemExit(main())
