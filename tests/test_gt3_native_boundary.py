import unittest

from research.gt3.native_boundary import check_endpoint, _CONTEXT, _FIELDS, _QUEUE, _SERVER
from research.gt3.direct_attachment import DirectRejected
from tests.test_gt3_direct_attachment import Backend, Client


class NativeBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.backend = Backend()
        self.client = Client('/a', backend=self.backend)
        self.client.memory.update({_CONTEXT+off: 0 for off in _FIELDS.values()})
        self.values(magic0=0xac1dcafe, magic1=0xdeadbeaf,
                    recv_buffer=0x004aaf40, send_buffer=0x004aaf00,
                    server_id=0x45574650, server_handler=0x0026e5c0,
                    server_buffer=0x004aaf40, server_queue=_QUEUE,
                    queue_registered=_SERVER, control_server=1, frame_server=2)

    def values(self, **kwargs):
        self.client.memory.update({_CONTEXT+_FIELDS[k]: v for k, v in kwargs.items()})

    def check(self):
        try:
            return check_endpoint('/a', backend=self.backend,
                                  factory=lambda *a, **kw: self.client)
        finally:
            self.assertTrue(self.client.closed)

    def test_registered_before_prelink(self):
        report = self.check()
        self.assertEqual(report.native_state, 'prelink-candidate')
        self.assertEqual(report.sif_state, 'native-sif-registered-and-bound')
        self.assertTrue(report.original_pfwe_registered)
        self.assertTrue(report.native_clients_bound)
        self.assertFalse(report.rpc_activity_observed)
        self.assertFalse(report.execution_boundary_proven)
        self.assertFalse(report.installation_allowed)

    def test_paused_is_not_execution_boundary(self):
        self.client.status = 1
        self.assertFalse(self.check().execution_boundary_proven)

    def test_wrong_server_handler(self):
        self.values(server_handler=4)
        row = self.check()
        self.assertFalse(row.original_pfwe_registered)
        self.assertEqual(row.sif_state, 'registration-unverified')

    def test_unbound_client(self):
        self.values(frame_server=0)
        self.assertEqual(self.check().sif_state, 'native-pfwe-registered')

    def test_uninitialized_context(self):
        self.values(magic0=0)
        row = self.check()
        self.assertFalse(row.original_pfwe_registered)
        self.assertFalse(row.native_clients_bound)
        self.assertEqual(row.sif_state, 'uninitialized-or-unrecognized')

    def test_activity_is_observation_only(self):
        self.values(control_packet=0x12345678)
        self.assertTrue(self.check().rpc_activity_observed)

    def test_changing_samples(self):
        def change(client):
            if client.word_calls == 6:
                self.values(queue_active=1)
        self.client.on_words = change
        row = self.check()
        self.assertEqual(row.sif_state, 'changing')
        self.assertFalse(row.original_pfwe_registered)
        self.assertFalse(row.installation_allowed)

    def test_transport_change_rejects(self):
        self.client.on_words = lambda c: setattr(c, 'epoch', 2)
        with self.assertRaises(DirectRejected):
            self.check()


if __name__ == '__main__':
    unittest.main()
