import copy
import hashlib
import json
import unittest

from tools.verify_cobra_trace import verify


def pair(counter=65535, header=b'J1'):
    sources = [header + b'\x00\x00\x03' + bytes([7+i, 255]) for i in range(2)]
    before = [dict(frame_counter=counter, mode=3, state=0x600, flags=1+8*i,
                   ack=0, expected=255, rx_header='00000000', source_bytes=len(s),
                   source_sha256=hashlib.sha256(s).hexdigest()) for i,s in enumerate(sources)]
    after = [dict(a, frame_counter=(counter+1)&65535, ack=sources[1-i][5], expected=0)
             for i,a in enumerate(before)]
    return dict(before=before, after=after, source_payloads=[s.hex() for s in sources],
                receipts=[dict(peer_ack=sources[1-i][5], peer_sequence=255,
                               sequence_relation='expected') for i in range(2)])


class TraceTests(unittest.TestCase):
    def test_revisions_and_rollover(self):
        for revision, header in (('jp', b'J1'), ('ex', b'U1')):
            result=verify([json.dumps(pair(header=header))],revision)
            self.assertEqual(result['last_counters'],(0,0))
            self.assertEqual(result['receipts'],{'expected':2})
    def test_discontinuity(self):
        with self.assertRaisesRegex(ValueError,'discontinuity'):
            verify([json.dumps(pair()), json.dumps(pair(1))],'jp')
    def test_malformed_and_empty(self):
        for trace in ([], ['{}'], ['not json']):
            with self.assertRaises(ValueError):verify(trace,'jp')
    def test_corrupted_receipt_and_role(self):
        for field,value in (('ack',99),('flags',1),('frame_counter',2),('rx_header','4a310000')):
            row=pair();row['after'][1][field]=value
            with self.assertRaises(ValueError):verify([json.dumps(row)],'jp')
    def test_hash_and_revision(self):
        row=pair();row['before'][0]['source_sha256']='bad'
        with self.assertRaisesRegex(ValueError,'hash'):verify([json.dumps(row)],'jp')
        with self.assertRaisesRegex(ValueError,'format'):verify([json.dumps(pair())],'ex')
