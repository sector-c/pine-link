# SPDX-License-Identifier: GPL-3.0-only
"""Original stock Cobra UART layout probe, for the owner-mode bridge only.

No EE writes, no generic bridge entrypoint, and no queue-flush method.
A PINE socket is not a VM-reset lock; the owning bridge must be cooperatively
stopped before any planned VM shutdown/restart.
"""
import struct

IOP=0xBC000000
GLOBAL=0x05FF40
TX_BUF=0x05B400
RX_BUF=0x05B500
TX_CAP=256
RX_CAP=512
CODE_WORDS={
 0x05F270:0x3C140006,
 0x05F274:0x2694FF40,
 0x05F2DC:0x8ED30008,
 0x05F2E0:0x8ED0000C,
 0x05F3AC:0xAED0000C,
}
INIT=bytes.fromhex('020710000000310325')

class BridgeRejected(RuntimeError):
    pass

def _packet_ok(packet):
    if len(packet)<8 or packet[0]!=2 or packet[1]+2!=len(packet) or packet[-2]!=3:
        return False
    checksum=0
    for byte in packet[1:-1]:checksum ^= byte
    return checksum==packet[-1]

def _read_globals(peer):
    values=peer.words(IOP+GLOBAL+offset for offset in (0,0x10,0x14,0x18,0x1c,0x20,0x24,0x28,0x2c))
    if len(values)!=9:raise BridgeRejected('short original UART global snapshot')
    return dict(zip(('state','tx_ptr','tx_cap','tx_cons','tx_prod','rx_ptr','rx_cap','rx_prod','rx_cons'),values))

def _check_globals(m):
    if (m['state'],m['tx_ptr'],m['tx_cap'],m['rx_ptr'],m['rx_cap']) != (0x004E2111,TX_BUF,TX_CAP,RX_BUF,RX_CAP):
        raise BridgeRejected('unverified Cobra UART global structure')
    if not 0<=m['tx_prod']<TX_CAP or not 0<=m['tx_cons']<TX_CAP:
        raise BridgeRejected('invalid TX cursors')
    if not 0<=m['rx_prod']<RX_CAP or not 0<=m['rx_cons']<RX_CAP:
        raise BridgeRejected('invalid RX cursors')

def _check_original_code(peer):
    actual=peer.words(IOP+offset for offset in CODE_WORDS)
    if len(actual)!=len(CODE_WORDS) or dict(zip(CODE_WORDS,actual))!=CODE_WORDS:
        raise BridgeRejected('original UART code fingerprint mismatch')

def _send_all(peer, addresses_and_values):
    items=tuple(addresses_and_values)
    for off in range(0,len(items),100):
        payload=b''.join(struct.pack('<BIB',4,address,value) for address,value in items[off:off+100])
        if peer.call(payload):raise BridgeRejected('unexpected Write8 reply')

class StockUartBridge:
    """Shared startup and read-only TX helper; owner mode supplies all steps."""
    def __init__(self,peer,reader,epoch):
        self.peer=peer
        self.reader=reader
        self.epoch=epoch
        self.tx_cursor=None
        self.accepted=False
        self.tx_bytes=0
        self.rx_bytes=0
        self.tx_batches=0
        self.rx_batches=0
        self.pending_tx=bytearray()
        self.pending_offsets=[]
        self.invalid_tx_since=None
        self.last_tx_resample=0

    def _verify_connection(self):
        if not self.peer.connection_is_pinned(self.epoch):
            raise BridgeRejected('PINE peer generation changed')

    def try_attach(self):
        self._verify_connection()
        try:
            m=_read_globals(self.peer)
        except RuntimeError:
            return False
        if m['state']!=0x004E2111:return False
        _check_globals(m)
        _check_original_code(self.peer)
        txpos=m['tx_prod']
        if txpos==0:
            self.tx_cursor=0
        elif txpos==len(INIT):
            words=self.peer.words(IOP+TX_BUF+i for i in (0,4,8))
            initial=struct.pack('<3I',*words)[:len(INIT)]
            if initial!=INIT:raise BridgeRejected('unverified first reader command')
            self.tx_cursor=0
        else:
            raise BridgeRejected('reader attached too late; restart disposable VM')
        self.accepted=True
        return True

    def _reread_tx_offsets(self,offsets):
        aligned=sorted(set(off & ~3 for off in offsets))
        values=self.peer.words(IOP+TX_BUF+off for off in aligned)
        if len(values)!=len(aligned):raise BridgeRejected('short UART TX resample')
        words=dict(zip(aligned,values))
        return bytes((words[o & ~3]>>(8*(o & 3))) & 255 for o in offsets)
