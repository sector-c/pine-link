import json
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path
from unittest.mock import Mock

from arcade_profiles import PROFILES
from engines.contract import capabilities_for, valid_driver
from hub.arbitration import ProtocolChoice
from protocol_registry import load, scan

ROOT = Path(__file__).resolve().parents[1] / 'protocols'


class EngineContractTests(unittest.TestCase):
    def test_all_profiles_have_trusted_capabilities(self):
        registry = scan(ROOT)
        self.assertFalse(registry.issues)
        self.assertEqual(len(registry.entries), 8)
        for p in registry.entries.values():
            with self.subTest(profile=p.id):
                cap = p.capabilities
                self.assertEqual(cap.min_nodes, 2)
                self.assertEqual(cap.max_nodes, p.nodes)
                self.assertFalse(cap.supports_size(1))
                self.assertFalse(cap.supports_size(p.nodes + 1))
                self.assertEqual(ProtocolChoice.from_profile(p).capabilities, cap)
                if p.engine == 'gt3-managed-v1':
                    self.assertEqual((cap.max_nodes, cap.attachment, cap.membership),
                                     (8, 'managed-only', 'pre-frame-confirmed'))
                    self.assertTrue(cap.independent_staging)
                elif p.engine == 'system246-ilsock-relay-v1':
                    self.assertEqual((cap.max_nodes, cap.attachment, cap.membership),
                                     (2, 'explicit-pair', 'fixed'))
                    self.assertFalse(cap.independent_staging)
                elif p.engine == 'system2x6-observe-v1':
                    self.assertEqual((cap.max_nodes, cap.attachment, cap.membership),
                                     (2, 'observation-only', 'fixed'))
                    self.assertFalse(cap.independent_staging)
                else:
                    self.assertEqual((cap.max_nodes, cap.attachment, cap.membership),
                                     (2, 'legacy-auto-pair', 'fixed'))
                    self.assertFalse(cap.independent_staging)

    def test_cobra_is_observation_only(self):
        for p in PROFILES:
            choice = ProtocolChoice.from_arcade(p)
            self.assertTrue(choice.observation_only)
            self.assertEqual(choice.capabilities.attachment, 'observation-only')
            self.assertEqual(choice.capabilities.max_nodes, 2)

    def test_optional_declaration_roundtrip_and_rejects_escalation(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / 'candidate.protocol'
            for path in ROOT.glob('*.protocol'):
                raw = json.loads(path.read_text())
                cap = asdict(load(path).capabilities)
                raw['capabilities'] = cap
                file.write_text(json.dumps(raw))
                self.assertEqual(asdict(load(file).capabilities), cap)
                for change in ({'max_nodes': 9}, {'min_nodes': True},
                               {'membership': 'mid-race'}, {'attachment': 'automatic'},
                               {'independent_staging': 1}, {'execute': 'module'}):
                    raw['capabilities'] = dict(cap, **change)
                    file.write_text(json.dumps(raw))
                    with self.subTest(profile=path.name, change=change), self.assertRaises(ValueError):
                        load(file)

    def test_capacity_and_driver_contract(self):
        self.assertEqual(capabilities_for('gt3-managed-v1', 3).max_nodes, 3)
        for engine, count in [('ee-ring-relay-v1', 3), ('gt3-managed-v1', 9),
                              ('gt3-managed-v1', True), ('unknown', 2)]:
            with self.assertRaises(ValueError): capabilities_for(engine, count)
        self.assertTrue(valid_driver(Mock()))
        self.assertFalse(valid_driver(object()))
