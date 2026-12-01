"""Both startup orders are supported by design, without spoofing a real IRX."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from adapters.gt3.startup import (
    PreparedSlot, SetupRejected, prepare_slot, inspect_slot, slot_directory,
    startup_status,
)
from adapters.gt3.hostfs_bridge import Mailbox, HostBridge, SimulatedIop, FILE_BYTES, TX_NAME, RX_NAME
from research.gt3.data_only_iop_loader import MODULES, GAME_SERIAL, GAME_CRC, PATCH_TEXT


class StartupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def sample_stage(self):
        target = slot_directory(self.root, 2)
        media = target/'media'
        media.mkdir(parents=True)
        (media/'GT3.iso').write_bytes(b'test')
        for module in MODULES:
            (media/module).write_bytes(b'unedited')
        (target/'patches').mkdir()
        (target/'patches'/f'{GAME_SERIAL}_{GAME_CRC}.pnach').write_text(PATCH_TEXT)
        return target

    def test_observed_game_without_prepared_adapter_requires_restart(self):
        r = startup_status(1, guest_running=True)
        self.assertEqual(r.state, 'restart-required')
        self.assertFalse(r.boot_prepared)
        self.assertEqual(startup_status(1).state, 'setup-required')

    def test_original_staging_is_never_mistaken_for_multiplayer(self):
        target = self.sample_stage()
        report = {'schema':1,'game':GAME_SERIAL,'crc':GAME_CRC,'slot':2,
                  'module_mode':'original-only','bridge_files':[TX_NAME,RX_NAME],
                  'io_protocol':'pine-gt3-hostfs-v1','status':'adapter-not-implemented'}
        (target/'pine_gt3_setup.json').write_text(json.dumps(report))
        for name in (TX_NAME,RX_NAME):
            (target/'media'/name).write_bytes(bytes(FILE_BYTES))
        def validate(_): return None
        with patch('adapters.gt3.startup.check_original_irx',validate):
            prepared = inspect_slot(self.root,2)
        self.assertFalse(prepared.supports_link)
        self.assertEqual(startup_status(2,prepared=prepared,guest_running=False).state,'adapter-not-ready')
        self.assertEqual(startup_status(2,prepared=prepared,guest_running=True).state,'adapter-not-ready')

    def test_tampered_module_and_missing_bridge_rejected(self):
        target = self.sample_stage()
        report = {'schema':1,'game':GAME_SERIAL,'crc':GAME_CRC,'slot':2,
                  'module_mode':'original-only','bridge_files':[TX_NAME,RX_NAME],
                  'io_protocol':'pine-gt3-hostfs-v1','status':'adapter-not-implemented'}
        (target/'pine_gt3_setup.json').write_text(json.dumps(report))
        for name in (TX_NAME,RX_NAME):
            (target/'media'/name).write_bytes(bytes(FILE_BYTES))
        with self.assertRaises(SetupRejected): inspect_slot(self.root,2)
        with patch('adapters.gt3.startup.check_original_irx',lambda _x:None):
            (target/'media'/TX_NAME).unlink()
            with self.assertRaises(SetupRejected): inspect_slot(self.root,2)
            (target/'media'/TX_NAME).write_bytes(bytes(FILE_BYTES))
            (target/'patches'/f'{GAME_SERIAL}_{GAME_CRC}.pnach').write_text('hook=1,EE')
            with self.assertRaises(SetupRejected): inspect_slot(self.root,2)

    def test_prepare_requires_explicit_research_approval(self):
        with self.assertRaises(SetupRejected):
            prepare_slot(self.root/'orig.iso', self.root,1)
        with self.assertRaises(SetupRejected):
            slot_directory(self.root,0)
        with self.assertRaises(SetupRejected):
            slot_directory(self.root,9)

    def test_preboot_stage_is_per_slot_and_not_overwritten(self):
        iso = self.root/'original.iso'
        iso.write_bytes(b'iso')
        def stage(_iso, output, confirm_disposable=False):
            self.assertTrue(confirm_disposable)
            target = Path(output)
            target.mkdir(parents=True)
            (target/'media').mkdir()
            (target/'media'/'GT3.iso').write_bytes(b'iso')
            for module in MODULES:
                (target/'media'/module).write_bytes(b'original')
            (target/'patches').mkdir()
            (target/'patches'/f'{GAME_SERIAL}_{GAME_CRC}.pnach').write_text(PATCH_TEXT)
        with (patch('adapters.gt3.startup.stage_original_modules',side_effect=stage),
              patch('adapters.gt3.startup.check_original_irx',lambda _x:None)):
            a=prepare_slot(iso,self.root,1,confirm_disposable=True)
            b=prepare_slot(iso,self.root,2,confirm_disposable=True)
            self.assertNotEqual(a.media,b.media)
            self.assertEqual((a.media/TX_NAME).stat().st_size, FILE_BYTES)
            self.assertEqual((b.media/TX_NAME).stat().st_size, FILE_BYTES)
            with self.assertRaises(SetupRejected):
                prepare_slot(iso,self.root,1,confirm_disposable=True)

    def test_prepared_qualified_mock_can_connect_either_order(self):
        media = self.root/'media'
        media.mkdir()
        stage = PreparedSlot(1,self.root,media,media/'GT3.iso',self.root/'patch','verified-hostfs-v1')
        host = HostBridge(media)
        self.assertEqual(startup_status(1,prepared=stage,guest_running=False,bridge=host).state,
                         'prepared-awaiting-boot')
        guest = SimulatedIop(media)
        guest.boot()
        self.assertEqual(startup_status(1,prepared=stage,guest_running=True,bridge=host).state,
                         'awaiting-ack')
        guest.poll()
        self.assertTrue(startup_status(1,prepared=stage,guest_running=True,bridge=host).host_connected)

        # Guest first, host later: same prepared adapter, no game restart.
        media2 = self.root/'media2'
        media2.mkdir()
        guest2 = SimulatedIop(media2)
        guest2.boot()
        late = HostBridge(media2)
        prepared2=PreparedSlot(2,self.root,media2,media2/'GT3.iso',self.root/'patch','verified-hostfs-v1')
        self.assertEqual(startup_status(2,prepared=prepared2,guest_running=True,bridge=late).state,
                         'awaiting-ack')
        guest2.poll()
        self.assertTrue(startup_status(2,prepared=prepared2,guest_running=True,bridge=late).host_connected)


    def test_supervisor_detects_live_gt3_but_refuses_unprepared_game(self):
        from dataclasses import dataclass
        from adapters.gt3.startup import Gt3StartupSupervisor
        from research.gt3.observe_stock import EXPECTED_IDENTITY
        @dataclass
        class Node:
            slot:int = 1
            info:tuple = (EXPECTED_IDENTITY,0)
            session:int = 0
            quarantined:bool = False
            discovery_issue:str = ''
            process_owned:bool = False
            connection_epoch:int = 1
            process:object = 123
        class Hub:
            def __init__(self): self.nodes = [Node()]
            def snapshot(self): return self.nodes
        hub=Hub()
        supervisor=Gt3StartupSupervisor(hub,self.root,slots=(1,2))
        observed=supervisor.advance()
        self.assertEqual(tuple(x.state for x in observed),('restart-required','setup-required'))
        self.assertEqual(supervisor.advance(),())
        hub.nodes[0].info = (('other','game','1'),0)
        changes=supervisor.advance()
        self.assertEqual(tuple((x.slot,x.state) for x in changes),((1,'setup-required'),))
        supervisor.close()


if __name__ == '__main__': unittest.main()
