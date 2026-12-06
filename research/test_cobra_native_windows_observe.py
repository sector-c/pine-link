"""Host-independent tests of the fixed read-only snapshot contract."""
import unittest
from arcade_profiles import EX,JP
from tools.cobra_native_windows_observe import sample


class FakePeer:
    endpoint='28011'
    def __init__(self,profile):
        self.client=self
        self.checks=0
        d=profile.data_delta
        self.mem={a:w for a,w in profile.signatures}
        for a in (0xc73080+d,0xc73900+d):
            self.mem[a+16]=0x80001201;self.mem[a+48]=0x840
        self.mem[0x4873fc+d]=1
        self.mem[0xc73940+d]=0xfffffde0
        for a in (0xc741b0,0xc741b4,0xc741b8):self.mem[a+d]=0xffffffff
    def check(self):self.checks+=1
    def info(self):return (('nm00021','00000000',''),0)
    def words(self,addresses):return tuple(self.mem.get(a-0x80000000,0) for a in addresses)


class ProbeTests(unittest.TestCase):
    def test_both_profiles(self):
        for profile in (EX,JP):
            peer=FakePeer(profile);row=sample(peer,profile,lambda:0)
            self.assertEqual(row['socket_service'],[0x80001201]*2)
            self.assertEqual(row['socket_capacity'],[2112]*2)
            self.assertEqual(row['socket_handles'],[0xffffffff]*3)
            self.assertEqual(row['rx_result_word'],0xfffffde0)
            self.assertEqual(peer.checks,2)
            self.assertFalse(row['installation_allowed'])
    def test_unknown_code_rejected(self):
        with self.assertRaisesRegex(RuntimeError,'fingerprint'):
            sample(FakePeer(EX),JP)
