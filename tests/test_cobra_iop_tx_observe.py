# SPDX-License-Identifier: GPL-3.0-only
import unittest
from tools.cobra_iop_tx_observe import IOP_SIZE, HistoryMonitor, locate_history, AmbiguousHistory, _INIT

EJECT=bytes.fromhex('0206800000000385')


def frame_at(pos, data):
    ram=bytearray(IOP_SIZE)
    ram[pos:pos+len(data)]=data
    return bytes(ram)


class TxObserveTests(unittest.TestCase):
    def test_missing_and_short_snapshot(self):
        self.assertIsNone(locate_history(bytes(IOP_SIZE)))
        with self.assertRaises(ValueError):locate_history(b'bad')

    def test_unique_init_and_eject(self):
        row=locate_history(frame_at(0x10200,_INIT*5+EJECT*6))
        self.assertEqual(row.offset,0x10200)
        self.assertEqual(row.commands,(0x10,)*5+(0x80,)*6)

    def test_append_only_increment(self):
        mon=HistoryMonitor()
        self.assertEqual(mon.advance(frame_at(0x12000,_INIT*2)),(_INIT,)*2)
        self.assertEqual(mon.advance(frame_at(0x12000,_INIT*2)),())
        self.assertEqual(mon.advance(frame_at(0x12000,_INIT*3+EJECT)),(_INIT,EJECT))
        self.assertEqual(mon.offset,0x12000)

    def test_reuse_fails_closed(self):
        mon=HistoryMonitor()
        mon.advance(frame_at(0x20000,_INIT*2))
        with self.assertRaisesRegex(RuntimeError,'regressed'):
            mon.advance(frame_at(0x20000,b'unrelated data'))
        with self.assertRaisesRegex(RuntimeError,'invalidated'):
            mon.advance(frame_at(0x20000,_INIT*3))

    def test_altered_packets_fail_closed(self):
        mon=HistoryMonitor();mon.advance(frame_at(0x20000,_INIT*2))
        with self.assertRaisesRegex(RuntimeError,'regressed'):
            mon.advance(frame_at(0x20000,_INIT+EJECT))

    def test_ambiguous_candidates_rejected(self):
        ram=bytearray(IOP_SIZE)
        ram[0x800:0x812]=_INIT*2
        ram[0x2800:0x2812]=_INIT*2
        with self.assertRaises(AmbiguousHistory):locate_history(bytes(ram))

    def test_corrupt_following_frame_not_accepted(self):
        bad=bytearray(EJECT);bad[-1]^=0xff
        row=locate_history(frame_at(0x1800,_INIT*2+bad))
        self.assertEqual(row.frames,(_INIT,_INIT))

    def test_requires_repeated_init(self):
        self.assertIsNone(locate_history(frame_at(0x1800,_INIT+EJECT)))

if __name__=='__main__':unittest.main()
