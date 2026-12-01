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

    def test_incomplete_or_stale_spool_rejected(self):
        with self.assertRaises(ValueError): decode(snapshot()[:64])
        data=bytearray(snapshot())
        data[31*4:31*4+4]=b'\0\0\0\0'
        with self.assertRaises(ValueError): decode(data)


if __name__=='__main__':
    unittest.main()
