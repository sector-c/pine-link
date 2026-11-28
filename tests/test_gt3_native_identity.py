import struct
import unittest
from research.gt3.native_live import GT3_IDENTITY, check_gt3_identity


def reply(serial='PBPX-95503', crc='8aa991b0', version='1.10', status=0):
    parts=[]
    for text in (serial,crc,version):
        data=text.encode()+b'\0'
        parts.append(struct.pack('<I',len(data))+data)
    return b''.join(parts)+struct.pack('<I',status)


class NativeIdentityTests(unittest.TestCase):
    def test_valid_exact_identity(self):
        self.assertEqual(check_gt3_identity(reply()),GT3_IDENTITY)

    def test_substrings_do_not_pass_as_field_identity(self):
        for fields in (
            ('PBPX-95503-extra', '8aa991b0', '1.10'),
            ('PBPX-95503', 'crc8aa991b0', '1.10'),
            ('PBPX-95503', '8aa991b0', '1.10-beta'),
            ('PBPX-95503', '8aa991b0', '0.1.10'),
            ('PBPX-95503 8aa991b0 1.10','00000000','1.10'),
        ):
            with self.subTest(fields=fields),self.assertRaises(RuntimeError):
                check_gt3_identity(reply(*fields))

    def test_vm_not_running(self):
        for status in (1,2,3):
            with self.subTest(status=status), self.assertRaises(RuntimeError):
                check_gt3_identity(reply(status=status))

    def test_malformed_reply(self):
        for raw in (b'',reply()[:-1],reply()+b'garbage',b'\0'*12):
            with self.subTest(raw=raw[:12]),self.assertRaises(RuntimeError):
                check_gt3_identity(raw)


if __name__=='__main__':
    unittest.main()
