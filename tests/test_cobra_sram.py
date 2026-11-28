import tempfile
import unittest
from pathlib import Path
import struct
import cobra_sram as s

# Artificial table and synthetic payloads only; not native test fixtures.
TABLE = tuple((i * 5879 + 123) & 0xffff for i in range(256))


def fixture():
    image = bytearray((i * 37 + 17) & 255 for i in range(s.SIZE))
    for base in s.RECORDS:
        struct.pack_into('<I', image, base + s.ROLE_OFFSET, 0)
        struct.pack_into('<I', image, base + s.MARKER_OFFSET, s.MARKER)
        struct.pack_into('<H', image, base + s.CHECKSUM_OFFSET,
                         s.checksum(image[base:base+s.CHECKSUM_OFFSET], TABLE))
    return bytes(image)


class CabinetTests(unittest.TestCase):
    def test_roundtrip_and_preservation(self):
        original = fixture()
        changed = s.prepare(original, TABLE, 2)
        allowed = {base + offset for base in s.RECORDS for offset in
                   (s.ROLE_OFFSET, s.CHECKSUM_OFFSET, s.CHECKSUM_OFFSET+1)}
        self.assertTrue({i for i,(a,b) in enumerate(zip(original, changed)) if a != b} <= allowed)
        self.assertEqual(s.inspect(changed, TABLE), 2)
        self.assertEqual(s.prepare(changed, TABLE, 2), changed)
        self.assertEqual(s.prepare(changed, TABLE, 1), original)

    def test_pair_assignment(self):
        a = fixture(); b = s.prepare(a, TABLE, 2)
        self.assertEqual(s.assign_pair(a,b,TABLE), (a,b))
        self.assertEqual(s.assign_pair(b,a,TABLE), (b,a))
        self.assertEqual(s.assign_pair(a,a,TABLE), (a,b))
        self.assertEqual(s.assign_pair(b,b,TABLE), (b,a))

    def test_invalid(self):
        a = fixture()
        for damaged in (a[:-1], b'\0'*s.SIZE, bytes([a[0]^1])+a[1:]):
            with self.assertRaises(ValueError): s.inspect(damaged,TABLE)
        bad=bytearray(a)
        struct.pack_into('<I',bad,s.ROLE_OFFSET,2)
        struct.pack_into('<H',bad,s.CHECKSUM_OFFSET,s.checksum(bad[:s.CHECKSUM_OFFSET],TABLE))
        with self.assertRaises(ValueError): s.inspect(bad,TABLE)
        for pcb in (0,3,True):
            with self.assertRaises(ValueError): s.prepare(a,TABLE,pcb)
        with self.assertRaises(ValueError): s.load_table(b'unknown','jp')
        with self.assertRaises(ValueError): s.load_table(b'unknown','other')

    def test_conflicting_valid_records(self):
        a=fixture(); b=s.prepare(a,TABLE,2)
        mixed=a[:s.RECORD_SIZE]+b[s.RECORD_SIZE:]
        with self.assertRaises(ValueError): s.inspect(mixed,TABLE)

    def test_copy_never_overwrites(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'sram.bin'; original=fixture()
            s.write_copy(path,original)
            with self.assertRaises(FileExistsError): s.write_copy(path,s.prepare(original,TABLE,2))
            self.assertEqual(path.read_bytes(),original)


if __name__ == '__main__': unittest.main()
