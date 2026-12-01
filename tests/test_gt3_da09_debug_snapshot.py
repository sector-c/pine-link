"""Pure read-only DA09 diagnostic decoder regression checks."""
import struct
import tempfile
from pathlib import Path
import unittest

from research.gt3.iop_live_probe.da09_debug_snapshot import (
    decode_snapshot, read_snapshot, _MARKERS,
)


class Da09SnapshotTests(unittest.TestCase):
    def sample(self):
        a = [0] * 78
        for i, v in _MARKERS.items():
            a[i] = v
        a[2] = 104
        a[3] = 0
        a[4] = 1
        a[8] = 1
        a[9] = 5
        a[11] = 1
        a[13] = 1
        a[14] = 1
        a[35] = 0x31
        a[40] = 60000
        a[41] = 105
        a[70] = 17
        a[71] = 20
        a[30] = 3
        a[72] = 45
        a[73] = 42
        a[75] = 64
        return a

    def test_recover_original_sif_and_fifo_telemetry(self):
        v = decode_snapshot(struct.pack('<78I', *self.sample()))
        self.assertEqual((v['pfim_calls'], v['pfis_calls']), (104, 0))
        self.assertEqual((v['live_fault'], v['live_phase']), (1, 5))
        self.assertEqual((v['pfwe_queued'], v['pfwe_overflow']), (3, 0))
        self.assertTrue(v['status_accepted'])
        self.assertEqual(v['sif_queue_dispatches'], 105)

    def test_missing_or_torn_spool_not_misreported(self):
        a = self.sample()
        self.assertIsNone(decode_snapshot(struct.pack('<78I', *a)[:50]))
        a[76] = 0
        self.assertIsNone(decode_snapshot(struct.pack('<78I', *a)))
        a = self.sample()
        a[30] = 4
        self.assertIsNone(decode_snapshot(struct.pack('<78I', *a)))
        with tempfile.TemporaryDirectory() as p:
            self.assertIsNone(read_snapshot(p))
            (Path(p) / 'PINEGT3.DBG').write_bytes(
                struct.pack('<78I', *self.sample()))
            self.assertEqual(read_snapshot(p)['pfwe_enqueued'], 45)


if __name__ == '__main__':
    unittest.main()
