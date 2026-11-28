import unittest
from arcade_profiles import EX, JP, ee_address
from engines.cobra_tx_observe import sample_tx


class Client:
    def __init__(self, profile, counter=65535):
        self.profile = profile
        self.memory = {ee_address(a): w for a, w in profile.signatures}
        d = profile.data_delta
        self.memory.update({ee_address(0x75b980+d): counter,
                            ee_address(0x75b970+d): 2,
                            ee_address(0xc751c0+d): 0x75b170+d,
                            ee_address(0xc751c8+d): 8})
        self.data = profile.packet_header + ((counter+1)&65535).to_bytes(2,'big') + b'\x02\x00\x00\x00'
        self.drift = False
        self.status = 0
    def info(self):
        return ('nm00021','00000000',''), self.status
    def read(self, a):
        return self.memory.get(a, 0)
    def block(self, a, n):
        if self.drift:
            self.memory[ee_address(0x75b980+self.profile.data_delta)] = 10
        return self.data


class TxObserveTests(unittest.TestCase):
    def test_ex_jp_and_counter_wrap(self):
        for profile in (EX, JP):
            s = sample_tx(Client(profile), profile)
            self.assertEqual((s.counter,s.mode,s.size), (65535,2,7))
    def test_drift_wrong_header_and_counter(self):
        c = Client(JP); c.drift = True
        self.assertIsNone(sample_tx(c, JP))
        c = Client(JP); c.data = b'U1' + c.data[2:]
        self.assertIsNone(sample_tx(c, JP))
        c = Client(JP); c.data = c.data[:2] + b'\x00\x01' + c.data[4:]
        self.assertIsNone(sample_tx(c, JP))
    def test_bad_pointer_length_and_status(self):
        c = Client(EX); c.memory[ee_address(0xc751c0)] = 0
        self.assertIsNone(sample_tx(c, EX))
        c = Client(EX); c.memory[ee_address(0xc751c8)] = 2047
        self.assertIsNone(sample_tx(c, EX))
        c = Client(EX); c.status = 1
        with self.assertRaises(RuntimeError): sample_tx(c, EX)
        with self.assertRaises(RuntimeError): sample_tx(Client(JP), EX)
    def test_short_read(self):
        c = Client(EX); c.data = c.data[:-1]
        with self.assertRaises(RuntimeError): sample_tx(c, EX)
