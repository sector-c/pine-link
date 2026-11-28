import unittest
import struct
from research.cobra_coop_eligibility import inspect_eligibility

class EligibilityTests(unittest.TestCase):
    def records(self, phase=53, status=0):
        a,b=bytearray(40),bytearray(40)
        struct.pack_into('<i', b, 0, phase)
        struct.pack_into('<i', b, 16, status)
        return a,b
    def test_native_entry(self):
        a,b=self.records()
        self.assertTrue(inspect_eligibility(3,a,b)['eligible'])
    def test_option_mismatch(self):
        for offset in (20,21,22,24):
            a,b=self.records();b[offset]=1
            self.assertEqual(inspect_eligibility(3,a,b)['reasons'],[f'option_{offset}_mismatch'])
    def test_option_class(self):
        a,b=self.records();a[25]=1;b[25]=3
        self.assertTrue(inspect_eligibility(3,a,b)['eligible'])
        b[25]=2
        self.assertFalse(inspect_eligibility(3,a,b)['eligible'])
        a[25]=2
        self.assertTrue(inspect_eligibility(3,a,b)['eligible'])
    def test_link_and_peer_status(self):
        a,b=self.records()
        self.assertFalse(inspect_eligibility(2,a,b)['eligible'])
        for phase,status in ((-1,-1),(53,1),(60,0)):
            a,b=self.records(phase,status)
            self.assertFalse(inspect_eligibility(3,a,b)['eligible'])
        a,b=self.records(59,0)
        self.assertTrue(inspect_eligibility(3,a,b)['eligible'])
    def test_signed_phase_and_selection(self):
        a,b=self.records(-1,0);struct.pack_into('<I',a,8,2)
        r=inspect_eligibility(3,a,b)
        self.assertTrue(r['eligible']);self.assertEqual(r['local_selection_bits'],2)
    def test_length(self):
        with self.assertRaises(ValueError):inspect_eligibility(3,bytes(39),bytes(40))
