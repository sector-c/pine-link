"""Synthetic qualification of read-only Cobra startup gating."""
import unittest
from arcade_profiles import EX, JP, ee_address
from engines.cobra_startup import CobraStartupMonitor, probe_native_pair
from tests.test_arcade_discovery import Client


def prepared(name, profile, role):
    p = Client(name, profile, role, status=0)
    d = profile.data_delta
    p.memory[ee_address(0xc751c8+d)] = 8
    p.memory[ee_address(0xc751cc+d)] = 0
    p.memory[ee_address(0xc75a00+d)] = 0
    p.memory[ee_address(0x75b970+d)] = 3
    p.memory[ee_address(0x75b170+d)] = int.from_bytes(profile.packet_header + b'\0\0', 'little')
    p.memory[ee_address(0x75b174+d)] = 3
    p.memory[ee_address(0x75b970+d+16)] = 10
    return p


class StartupTests(unittest.TestCase):
    def test_ex_readiness_progress_without_writes(self):
        a,b=prepared('a',EX,0),prepared('b',EX,1)
        m=CobraStartupMonitor(EX)
        self.assertEqual(m.poll((a,b)).state,'native-source-observed')
        for p in (a,b):p.memory[ee_address(0x75b970+16)] = 11
        self.assertTrue(m.poll((a,b)).native_source_active)

    def test_jp_revision_specific_offsets(self):
        a,b=prepared('a',JP,0),prepared('b',JP,1)
        m=CobraStartupMonitor(JP)
        self.assertEqual(m.poll((a,b)).revision,'cobra.jp')
        for p in (a,b):p.memory[ee_address(0x75b970+JP.data_delta+16)] = 11
        self.assertTrue(m.poll((a,b)).native_source_active)

    def test_wrong_revision_header_rejected(self):
        for profile, wrong in ((JP, b'U1'), (EX, b'J1')):
            a,b=prepared('a',profile,0),prepared('b',profile,1)
            b.memory[ee_address(0x75b170+profile.data_delta)] = int.from_bytes(wrong + b'\0\0', 'little')
            self.assertEqual(probe_native_pair((a,b),profile).state,'waiting-native-source')

    def test_paused_and_uninitialized_fail_closed(self):
        a,b=prepared('a',EX,0),prepared('b',EX,1)
        b.status=1
        self.assertEqual(probe_native_pair((a,b),EX).state,'waiting-running')
        b.status=0;b.memory[ee_address(0xc741bc)]=1
        self.assertEqual(probe_native_pair((a,b),EX).state,'waiting-native-initialization')

    def test_original_network_active_is_not_taken_over(self):
        a,b=prepared('a',EX,0),prepared('b',EX,1)
        b.memory[ee_address(0xc74190)]=8020
        self.assertEqual(probe_native_pair((a,b),EX).state,'native-network-active')

    def test_no_stalled_or_rewinding_progress_claim(self):
        a,b=prepared('a',EX,0),prepared('b',EX,1)
        m=CobraStartupMonitor(EX);m.poll((a,b))
        self.assertEqual(m.poll((a,b)).state,'waiting-native-progress')
        a.memory[ee_address(0x75b970+16)]=9
        b.memory[ee_address(0x75b970+16)]=11
        self.assertEqual(m.poll((a,b)).state,'waiting-native-progress')

    def test_unknown_or_alias_rejected_without_writes(self):
        a,b=prepared('a',EX,0),prepared('b',EX,1)
        with self.assertRaises(ValueError):probe_native_pair((a,b),object())
        with self.assertRaises(ValueError):probe_native_pair((a,a),EX)
        self.assertRaises(ValueError, probe_native_pair, (prepared('28011',EX,0),
                                                           prepared('028011',EX,1)), EX)

    def test_changed_signature_rejected(self):
        a,b=prepared('a',EX,0),prepared('b',EX,1)
        b.memory[ee_address(EX.signatures[0][0])]=0
        with self.assertRaisesRegex(RuntimeError,'signature'): probe_native_pair((a,b),EX)


if __name__=='__main__': unittest.main()
