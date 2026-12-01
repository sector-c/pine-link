"""The trigger is actual JVS P1 Start, not a host key or gun pedal."""
import unittest
from research.loco.jvs_start_edge import JVS_P1_START, JvsP1StartGate


class StartGateTests(unittest.TestCase):
    def sample(self, gate, bits, *, waiting=True, verified=True):
        return gate.sample(bits, reader_waiting=waiting, guest_verified=verified)

    def test_only_original_jvs_p1_start_bit(self):
        self.assertEqual(JVS_P1_START, 0x0080)
        gate=JvsP1StartGate()
        self.assertFalse(self.sample(gate,0))
        for unrelated in (0x8000,0x0008,0x0004,0x1000,0x007f,0xff7f):
            with self.subTest(bits=unrelated):
                self.assertFalse(self.sample(gate,unrelated))
        self.assertTrue(self.sample(gate,0x80|0x8000|0x0008))
        self.assertFalse(self.sample(gate,0x80))
        self.assertFalse(self.sample(gate,0))
        self.assertFalse(self.sample(gate,0x80))

    def test_start_held_before_waiting_cannot_insert(self):
        gate=JvsP1StartGate()
        self.assertFalse(self.sample(gate,0x80,waiting=False))
        self.assertFalse(self.sample(gate,0x80))
        self.assertFalse(self.sample(gate,0x80))
        self.assertFalse(self.sample(gate,0))
        self.assertTrue(self.sample(gate,0x80))

    def test_bad_guest_state_resets_gate(self):
        gate=JvsP1StartGate()
        self.assertFalse(self.sample(gate,0,waiting=True))
        self.assertFalse(self.sample(gate,0x80,waiting=False))
        self.assertFalse(self.sample(gate,0x80))
        self.assertFalse(self.sample(gate,0,verified=False))
        self.assertFalse(self.sample(gate,0x80))
        self.assertFalse(self.sample(gate,0))
        self.assertTrue(self.sample(gate,0x80))

    def test_one_edge_per_original_read_cycle(self):
        gate=JvsP1StartGate()
        self.assertFalse(self.sample(gate,0))
        self.assertTrue(self.sample(gate,0x80))
        self.assertFalse(self.sample(gate,0))
        self.assertFalse(self.sample(gate,0x80))
        self.assertFalse(self.sample(gate,0,waiting=False))
        self.assertFalse(self.sample(gate,0))
        self.assertTrue(self.sample(gate,0x80))

    def test_invalid_jvs_word_is_rejected(self):
        gate=JvsP1StartGate()
        for invalid in (None,True,-1,65536,'0x0080'):
            with self.subTest(value=invalid):
                with self.assertRaises(ValueError):
                    self.sample(gate,invalid)
        self.assertFalse(self.sample(gate,0x80))


if __name__=='__main__':
    unittest.main()
