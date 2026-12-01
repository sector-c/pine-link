"""Synthetic EE-memory PFIS marathon against the real PINE mailbox host.

Uses the DA09 observed 6,902/6,901 request counts as the workload target.
Does not claim actual EE native-code or stock-PCSX2 timing qualification.
"""
import struct
import unittest
from engines.ee_rpc_relay import REPLY, selector
from research.gt3.mailbox_host import MailboxHost
from tests.test_gt3_mailbox_host import Fake


class Da09PineRaceStress(unittest.TestCase):
    def test_two_console_6902_original_size_pfis_exchanges(self):
        peers = Fake(), Fake()
        host = MailboxHost(peers)
        host.step()
        for p in peers:
            p.put(p.layout.event, bytes(4))
        host.step()
        self.assertEqual(host.callbacks_acknowledged, 2)
        # Original PFIM membership mode 3, local slots 0 and 1.
        for member in range(2):
            for p in peers:
                p.request(0, member + 1, 0xc0000000 | member << 27, b'')
            host.step()
        count = 6902
        for seq in range(1, count + 1):
            for i,p in enumerate(peers):
                frame = struct.pack('<II', i, seq).ljust(124, b'\0')
                p.request(1, seq, selector(0 if seq == 1 else 1, seq), frame)
            host.step()
            for i,p in enumerate(peers):
                addr = p.layout.slots[1]
                self.assertEqual(p.read(addr+24), seq)
                reply = p.block(addr+160, REPLY)
                self.assertEqual(len(reply), 992)
                if seq > 1:
                    self.assertEqual(struct.unpack_from('<II', reply, 0), (i,seq-1))
                    self.assertEqual(struct.unpack_from('<II', reply,124), (1-i,seq-1))
        self.assertEqual(host.submitted, 4+2*count)
        self.assertFalse(host.faulted)
        for row in host.traffic_snapshot()['peers']:
            self.assertEqual(row['pfis_requests'],count)
            self.assertEqual(row['pfis_completions_published'],count)
            self.assertEqual(row['pfis_failure_replies'],0)
            self.assertEqual(row['pfis_future_replies'],0)
            self.assertEqual(row['pfis_frames_submitted'],count)
        self.assertEqual(host.callbacks_acknowledged,2)


if __name__ == '__main__': unittest.main()
