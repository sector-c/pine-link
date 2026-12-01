"""Regression tests for non-invasive 128-byte native PFIM SIF telemetry."""
import struct
import unittest
from research.gt3.iop_live_probe.pfim_queue_decode import decode


def snapshot(**kw):
    words=[0]*32
    words[0:2]=[0x47443347,0x31474244]
    words[15]=0x12345678;words[31]=0x21474451
    words[11]=1;words[13]=1;words[14]=1
    words[16]=41;words[24]=0x4D494650;words[25]=0x1000;words[26]=0x2000
    idx={'callbacks':2,'pending':19,'client':27}
    for name,value in kw.items():
        words[idx[name]]=value
    return struct.pack('<32I',*words)


class OriginalPfIMQueueDecodeTests(unittest.TestCase):
    def test_registered_waiting_for_original_ee_call(self):
        state=decode(snapshot())
        self.assertEqual(state['phase'],'awaiting-first-ee-pfim-request')
        self.assertTrue(state['native_pfim_service_registered'])
        self.assertEqual(state['pfim_callbacks'],0)

    def test_original_sif_call_queued_but_handler_not_dispatched(self):
        state=decode(snapshot(pending=0x900))
        self.assertEqual(state['phase'],'sif-request-queued-not-entered')

    def test_native_sif_handler_entered(self):
        state=decode(snapshot(callbacks=2))
        self.assertEqual(state['phase'],'pfim-handler-entered')

    def test_missing_service_rejected_from_success_status(self):
        data=bytearray(snapshot())
        struct.pack_into('<I',data,24*4,0)
        self.assertEqual(decode(data)['phase'],'missing-native-pfim-service')

    def test_guarded_native_sif_queue_has_disjoint_pfim_server(self):
        data=bytearray(snapshot())
        words=[0]*19
        words[10]=0xc4600;words[11]=0xc4660;words[12]=0xc46a4
        words[13:17]=[0x51503130,0x51503131,0x51503132,0x51503133]
        words[17]=0xc4660;words[18]=0x31504751
        data.extend(struct.pack('<19I',*words))
        state=decode(data)
        self.assertTrue(state['queue_memory_guard_intact'])
        self.assertTrue(state['queue_server_objects_disjoint'])
        self.assertEqual(state['queued_native_registration_head'],'0xc4660')

    def test_guard_failure_reported_independently_from_pfim_count(self):
        data=bytearray(snapshot())
        words=[0]*19
        words[10]=0xc4600;words[11]=0xc4660;words[12]=0xc46a4
        words[13:17]=[0,0x51503131,0x51503132,0x51503133]
        words[18]=0x31504751
        data.extend(struct.pack('<19I',*words))
        state=decode(data)
        self.assertFalse(state['queue_memory_guard_intact'])
        self.assertEqual(state['phase'],'native-sif-queue-overran-guard')

    def test_guarded_server_alias_is_separate_failure(self):
        data=bytearray(snapshot())
        words=[0]*19
        words[10]=0xc4600;words[11]=0xc4618;words[12]=0xc46a4
        words[13:17]=[0x51503130,0x51503131,0x51503132,0x51503133]
        words[18]=0x31504751
        data.extend(struct.pack('<19I',*words))
        self.assertEqual(decode(data)['phase'],'native-sif-queue-overlaps-pfim-server')

    def test_incomplete_or_stale_spool_rejected(self):
        with self.assertRaises(ValueError): decode(snapshot()[:64])
        data=bytearray(snapshot())
        data[31*4:31*4+4]=b'\0\0\0\0'
        with self.assertRaises(ValueError): decode(data)


if __name__=='__main__':
    unittest.main()
