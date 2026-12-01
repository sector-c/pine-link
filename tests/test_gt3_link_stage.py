"""Synthetic GT3 original EE/SIF lifecycle and pinned hub observation tests."""
from dataclasses import replace
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from research.gt3.link_stage import (
    sample_link_stage, observe_discovered_stage, LinkStageHistory,
    LINK_FIELDS, SIF_FIELDS, ADDRESSES,
)
from research.gt3.observe_stock import EXPECTED_IDENTITY, SIGNATURES
from research.gt3.native_boundary import _QUEUE, _SERVER
from research.gt3.direct_attachment import DirectRejected


class LinkStageTests(unittest.TestCase):
    def setUp(self):
        self.fields = dict.fromkeys([n for n, _ in LINK_FIELDS + SIF_FIELDS], 0)
        self.fields.update(
            magic0=0xac1dcafe, magic1=0xdeadbeaf, recv_buffer=0x004aaf40,
            send_buffer=0x004aaf00, queue_registered=_SERVER,
            server_id=0x45574650, server_handler=0x0026e5c0,
            server_buffer=0x004aaf40, server_queue=_QUEUE,
            control_server=0x00200000, frame_server=0x00300000,
            driver_pointer=0x004d1000, link_enabled=1, frame_sequence=31,
        )
        self.peer = Mock(spec=['connection_snapshot', 'connection_is_pinned', 'info', 'words'])
        self.peer.connection_snapshot.return_value = (7, 1234)
        self.peer.connection_is_pinned.return_value = True
        self.peer.info.return_value = (EXPECTED_IDENTITY, 0)
        self.peer.words.side_effect = self.words
        self.reads = 0

    def words(self, addresses):
        self.reads += 1
        addresses = tuple(addresses)
        if addresses == tuple(a for a, _ in SIGNATURES):
            return tuple(v for _, v in SIGNATURES)
        self.assertEqual(addresses, ADDRESSES)
        return tuple(self.fields[k] for k, _ in LINK_FIELDS + SIF_FIELDS)

    def test_original_sif_bound_and_link_enabled(self):
        row = sample_link_stage(self.peer)
        self.assertEqual(row.label, 'link-enabled')
        self.assertEqual(row.frame_sequence, 31)
        self.assertTrue(row.pfim_pfis_bound)
        self.assertFalse(row.installed_module_verified)
        self.assertFalse(row.menu_or_race_confirmed)
        self.assertFalse(row.safe_to_install)
        self.assertFalse(row.safe_to_reconnect)

    def test_preinit_and_link_lifecycle(self):
        self.fields.update(magic0=0, magic1=0)
        self.assertEqual(sample_link_stage(self.peer).label, 'before-or-after-iop-init')
        self.fields.update(magic0=0xac1dcafe, magic1=0xdeadbeaf)
        self.fields['control_server'] = 0
        self.assertEqual(sample_link_stage(self.peer).label, 'pfwe-registered')
        self.fields['control_server'] = 0x00500000
        self.fields['driver_pointer'] = 0
        self.assertEqual(sample_link_stage(self.peer).label, 'sif-clients-bound')
        self.fields['driver_pointer'] = 0x004cc000
        self.fields['link_enabled'] = 0
        self.assertEqual(sample_link_stage(self.peer).label, 'link-object-created')

    def test_unrecognized_pfwe_registration(self):
        self.fields['server_handler'] = 0xdeadbeef
        self.assertEqual(sample_link_stage(self.peer).label, 'ee-iop-initializing')

    def test_paused_cannot_authorize_automatic_reconnect(self):
        self.peer.info.return_value = (EXPECTED_IDENTITY, 1)
        row = sample_link_stage(self.peer)
        self.assertEqual(row.label, 'paused')
        self.assertFalse(row.safe_to_reconnect)

    def test_changing_registration_does_not_count_as_bound(self):
        original = self.words
        count = [0]
        def moving(addrs):
            result = original(addrs)
            if tuple(addrs) == ADDRESSES:
                count[0] += 1
                if count[0] == 2:
                    self.fields['frame_server'] = 3
                    return tuple(self.fields[k] for k, _ in LINK_FIELDS + SIF_FIELDS)
            return result
        self.peer.words.side_effect = moving
        row = sample_link_stage(self.peer)
        self.assertEqual(row.label, 'changing')
        self.assertFalse(row.pfim_pfis_bound)

    def test_reject_wrong_game_before_memory_access(self):
        self.peer.info.return_value = (('unrelated', '0', '0'), 0)
        with self.assertRaises(DirectRejected):
            sample_link_stage(self.peer)
        self.assertEqual(self.reads, 0)

    def test_connection_generation_must_stay_pinned(self):
        self.peer.connection_is_pinned.return_value = False
        with self.assertRaises(DirectRejected): sample_link_stage(self.peer)
        self.peer.connection_is_pinned.return_value = True
        self.peer.connection_snapshot.side_effect = [(7,1234), (8,1234)]
        with self.assertRaises(DirectRejected): sample_link_stage(self.peer)

    def test_reject_original_code_changed(self):
        def tampered(addresses):
            if tuple(addresses) == tuple(a for a, _ in SIGNATURES):
                return (0,) + tuple(v for _,v in SIGNATURES)[1:]
            return self.words(addresses)
        self.peer.words.side_effect = tampered
        with self.assertRaises(DirectRejected): sample_link_stage(self.peer)

    def test_progress_only_after_monotonic_frame_sequence(self):
        row = sample_link_stage(self.peer)
        tracker = LinkStageHistory()
        self.assertEqual(tracker.observe(row).label, 'link-enabled')
        self.assertEqual(tracker.observe(replace(row, frame_sequence=32)).label,
                         'frame-sequence-advanced')
        self.assertFalse(tracker.observe(replace(row, frame_sequence=33)).safe_to_reconnect)
        self.assertEqual(tracker.observe(replace(row, frame_sequence=20)).label, 'unknown')
        self.assertEqual(tracker.observe(replace(row, frame_sequence=40)).label, 'link-enabled')

    def test_pause_clears_history(self):
        row = sample_link_stage(self.peer)
        tracker = LinkStageHistory()
        tracker.observe(row)
        self.assertEqual(tracker.observe(replace(row, label='paused')).label, 'paused')
        self.assertEqual(tracker.observe(replace(row, frame_sequence=100)).label, 'link-enabled')

    def test_hub_borrows_owned_pine_and_unpins(self):
        process = SimpleNamespace(pid=1234, start_ticks=10)
        backend = Mock()
        backend.process_identity.return_value = process
        backend.socket_key.return_value = ('unix', 44, 55)
        client = self.peer
        client.pin_connection = Mock()
        client.unpin_connection = Mock()
        stage = observe_discovered_stage(
            client, '/tmp/pcsx2.sock.7651', backend, epoch=7,
            process=process, socket_key=(44, 55))
        self.assertEqual(stage.label, 'link-enabled')
        client.pin_connection.assert_called_once_with(7)
        client.unpin_connection.assert_called_once_with(7)

    def test_hub_never_pins_stale_ipc(self):
        self.peer.pin_connection = Mock()
        self.peer.unpin_connection = Mock()
        with self.assertRaises(DirectRejected):
            observe_discovered_stage(self.peer, '/tmp/a', Mock(), epoch=9,
                                     process=SimpleNamespace(pid=1234),
                                     socket_key=(1, 2))
        self.peer.pin_connection.assert_not_called()

    def test_history_requires_exact_evidence_type(self):
        with self.assertRaises(ValueError):
            LinkStageHistory().observe(object())


if __name__ == '__main__':
    unittest.main()
