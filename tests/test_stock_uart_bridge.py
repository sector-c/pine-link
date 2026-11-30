# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic guest IOP RAM for the stock Cobra serial data-only bridge."""
import importlib.util
from pathlib import Path
import struct
import unittest

FILE = Path(__file__).resolve().parents[1] / 'research/loco/stock_uart_bridge.py'
spec=importlib.util.spec_from_file_location('stock_uart_bridge', FILE)
stock=importlib.util.module_from_spec(spec)
spec.loader.exec_module(stock)


class FakePine:
    def __init__(self):
        self.ram=bytearray(0x200000)
        self.epoch=1
        self.pinned=True
        self.writes=[]
        for addr,val in stock.CODE_WORDS.items():
            self.set32(addr,val)
        for offset,value in ((0,0x004E2111),(0x10,stock.TX_BUF),(0x14,256),
                             (0x18,0),(0x1C,0),(0x20,stock.RX_BUF),(0x24,512),
                             (0x28,0),(0x2C,0)):
            self.set32(stock.GLOBAL+offset,value)

    def set32(self,a,v):
        struct.pack_into('<I',self.ram,a,v)

    def get32(self,a):
        return struct.unpack_from('<I',self.ram,a)[0]

    def words(self,addrs):
        return tuple(self.get32(a-stock.IOP) for a in addrs)

    def connection_is_pinned(self,epoch):
        return self.pinned and epoch==self.epoch

    def call(self,payload):
        pos=0
        while pos<len(payload):
            op=payload[pos]
            if op==4:
                _,address,value=struct.unpack_from('<BIB',payload,pos)
                self.ram[address-stock.IOP]=value
                self.writes.append((4,address,value))
                pos+=6
            elif op==6:
                _,address,value=struct.unpack_from('<BII',payload,pos)
                self.set32(address-stock.IOP,value)
                self.writes.append((6,address,value))
                pos+=9
            else:
                raise RuntimeError(f'unexpected PINE opcode {op}')
        return b''


class FakeReader:
    def __init__(self):
        self.sent=bytearray()
        self.rx=[]
        self.alive=True

    def sendall(self,data):
        self.sent.extend(data)

    def recv(self,n):
        if not self.alive:return b''
        if not self.rx:raise BlockingIOError()
        return self.rx.pop(0)


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.peer=FakePine()
        self.reader=FakeReader()
        self.bridge=stock.StockUartBridge(self.peer,self.reader,1)

    def test_attach_before_game_tx(self):
        self.assertTrue(self.bridge.try_attach())
        self.assertEqual(self.bridge.tx_cursor,0)
        self.assertFalse(self.peer.writes)

    def test_valid_pending_first_init_can_be_replayed(self):
        self.peer.ram[stock.TX_BUF:stock.TX_BUF+len(stock.INIT)]=stock.INIT
        self.peer.set32(stock.GLOBAL+0x1C,len(stock.INIT))
        self.assertTrue(self.bridge.try_attach())
        self.bridge.step()
        self.assertEqual(self.reader.sent,stock.INIT)

    def test_unverified_late_attach_refused(self):
        self.peer.set32(stock.GLOBAL+0x1C,22)
        with self.assertRaisesRegex(stock.BridgeRejected,'too late'):
            self.bridge.try_attach()

    def test_live_tx_init_and_enquiry_to_reader(self):
        self.bridge.try_attach()
        data=stock.INIT+b'\x05'
        self.peer.ram[stock.TX_BUF:stock.TX_BUF+len(data)]=data
        self.peer.set32(stock.GLOBAL+0x1C,len(data))
        self.bridge.step()
        self.assertEqual(self.reader.sent,data)
        self.assertEqual(self.bridge.tx_bytes,len(data))
        self.assertFalse(self.peer.writes)

    def test_reader_ack_and_framed_init_visible_only_after_producer_publish(self):
        self.bridge.try_attach()
        reply=bytes.fromhex('060206103030300325')
        self.reader.rx.append(reply)
        self.bridge.step()
        self.assertEqual(self.peer.ram[stock.RX_BUF:stock.RX_BUF+len(reply)],reply)
        self.assertEqual(self.peer.get32(stock.GLOBAL+0x28),len(reply))
        self.assertEqual(self.peer.get32(stock.GLOBAL+0x2C),0)
        self.assertEqual(self.peer.writes[-1],(6,stock.IOP+stock.GLOBAL+0x28,len(reply)))
        self.assertEqual(self.bridge.rx_bytes,len(reply))
        self.assertEqual(self.bridge.summary()['guest_instruction_patch'],False)

    def test_guest_consumption_and_second_response(self):
        self.bridge.try_attach()
        self.reader.rx.append(b'\x06')
        self.bridge.step()
        self.peer.set32(stock.GLOBAL+0x2C,1)
        self.reader.rx.append(bytes.fromhex('0206103030300325'))
        self.bridge.step()
        self.assertEqual(self.peer.get32(stock.GLOBAL+0x28),9)
        self.assertEqual(self.peer.get32(stock.GLOBAL+0x2C),1)

    def test_rx_ring_wrap(self):
        self.bridge.try_attach()
        self.peer.set32(stock.GLOBAL+0x28,510)
        self.peer.set32(stock.GLOBAL+0x2C,510)
        self.reader.rx.append(b'\x06\x02\x03\x04')
        self.bridge.step()
        self.assertEqual(self.peer.ram[stock.RX_BUF+510:stock.RX_BUF+512],b'\x06\x02')
        self.assertEqual(self.peer.ram[stock.RX_BUF:stock.RX_BUF+2],b'\x03\x04')
        self.assertEqual(self.peer.get32(stock.GLOBAL+0x28),2)

    def test_tx_ring_wrap(self):
        self.bridge.try_attach()
        self.bridge.tx_cursor=254
        self.peer.ram[stock.TX_BUF+254:stock.TX_BUF+256]=b'\x02\x07'
        self.peer.ram[stock.TX_BUF:stock.TX_BUF+2]=b'\x10\x31'
        self.peer.set32(stock.GLOBAL+0x1C,2)
        self.bridge.step()
        self.assertEqual(self.reader.sent,b'\x02\x07\x10\x31')

    def test_rx_full_fails_closed_without_any_write(self):
        self.bridge.try_attach()
        self.peer.set32(stock.GLOBAL+0x28,200)
        self.peer.set32(stock.GLOBAL+0x2C,201)
        self.reader.rx.append(b'\x06\x02')
        with self.assertRaisesRegex(stock.BridgeRejected,'RX ring full'):
            self.bridge.step()
        self.assertFalse(self.peer.writes)

    def test_stale_connection_fails_before_writes(self):
        self.bridge.try_attach()
        self.peer.pinned=False
        self.reader.rx.append(b'\x06')
        with self.assertRaisesRegex(stock.BridgeRejected,'generation'):
            self.bridge.step()
        self.assertFalse(self.peer.writes)

    def test_bad_uart_code_fails_before_traffic(self):
        self.peer.set32(0x05F270,0)
        with self.assertRaisesRegex(stock.BridgeRejected,'opcode'):
            self.bridge.try_attach()

    def test_bad_or_relocated_global_layout_fails_closed(self):
        self.peer.set32(stock.GLOBAL+0x20,0x5b900)
        with self.assertRaises(stock.BridgeRejected):
            self.bridge.try_attach()
        self.assertFalse(self.peer.writes)

    def test_inflight_uart_reset_blocks_publish(self):
        self.bridge.try_attach()
        self.reader.rx.append(b'\x06')
        real_call=self.peer.call
        def update_and_reset(payload):
            answer=real_call(payload)
            if payload[0]==4:
                self.peer.set32(stock.GLOBAL+0x20,0)
            return answer
        self.peer.call=update_and_reset
        with self.assertRaisesRegex(stock.BridgeRejected,'global structure'):
            self.bridge.step()
        self.assertEqual(self.peer.get32(stock.GLOBAL+0x28),0)
        self.assertFalse(any(op==6 for op,_,_ in self.peer.writes))

    def test_reader_disconnect_not_confused_with_empty_response(self):
        self.bridge.try_attach()
        self.reader.alive=False
        with self.assertRaisesRegex(stock.BridgeRejected,'disconnected'):
            self.bridge.step()

if __name__=='__main__':
    unittest.main()
