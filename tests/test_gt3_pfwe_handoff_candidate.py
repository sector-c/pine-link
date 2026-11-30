"""Offline-only build/audit of the separate PFWE handoff experiment."""
import hashlib
import json
from pathlib import Path
import shutil
import struct
import unittest
from unittest.mock import Mock, patch

from research.gt3.adapter_preparation import InstallRejected, build_late_guest
from research.gt3.build_guest import Arena, load_segment
from research.gt3.full_driver_plan import integration_plan
from research.gt3.hook_transaction import IDENTITY
from research.gt3.paused_pfim_bridge import verified_pfim_entry
from research.gt3.pfwe_handoff_candidate import build_handoff_guest, verify_native_primitives
from research.gt3.reloc_hooks import guest_symbols


def jal(address):
    return 0x0c000000 | ((address >> 2) & 0x03ffffff)


class PrimitiveAuditTests(unittest.TestCase):
    def setUp(self):
        self.peer = Mock(spec=['info', 'words'])
        self.peer.info.return_value = (IDENTITY, 1)
        self.words = (1, 2, 3)
        self.peer.words.return_value = self.words
        digest = hashlib.sha256(struct.pack('<III', *self.words)).hexdigest()
        override = patch('research.gt3.pfwe_handoff_candidate.PRIMITIVES', ((0x100000, 12, digest),))
        override.start()
        self.addCleanup(override.stop)

    def test_exact_double_read(self):
        verify_native_primitives(self.peer)
        self.assertEqual(self.peer.words.call_count, 2)

    def test_wrong_revision_or_running(self):
        self.peer.info.return_value = (IDENTITY, 0)
        with self.assertRaises(InstallRejected):
            verify_native_primitives(self.peer)
        self.peer.words.assert_not_called()

    def test_changed_second_sample(self):
        self.peer.words.side_effect = (self.words, (1, 2, 4))
        with self.assertRaisesRegex(InstallRejected, 'primitive differs'):
            verify_native_primitives(self.peer)


@unittest.skipUnless(shutil.which('clang') and shutil.which('ld.lld'), 'cross tools required')
class CandidateBuildTests(unittest.TestCase):
    def test_default_adapter_unchanged(self):
        arena = Arena(0x1801000, 0x8000)
        _, code = load_segment(build_late_guest(arena), arena)
        self.assertEqual(len(code), 1792)
        self.assertEqual(hashlib.sha256(code).hexdigest(),
                         '51be386afbd03d70d733638175b092b854fc39473a1f50284f4e60c5c95ddac3')

    def test_candidate_two_relocations_and_worker_gate(self):
        stock = json.loads((Path(__file__).resolve().parents[1] /
                            'research/gt3/native-patch-plan.json').read_text())
        for base in (0x1801000, 0x1d205c0):
            with self.subTest(base=base):
                arena = Arena(base, 0x8000)
                raw = build_handoff_guest(arena)
                _, code = load_segment(raw, arena)
                self.assertEqual(code, load_segment(build_handoff_guest(arena), arena)[1])
                symbols = guest_symbols(raw, required=('native_worker', 'pfwe_handoff_once',
                                                       'pfwe_handoff_wait', 'native_ignore'))
                self.assertEqual(len(integration_plan(raw, stock, worker_entry='late-pfim')['hooks']), 14)
                verified_pfim_entry(raw, code, base=base, mailbox=arena.mailbox)
                start = symbols['native_worker'] - base
                words = struct.unpack_from('<' + 'I' * 13, code, start)
                self.assertEqual(words[0], jal(symbols['pfwe_handoff_wait']))
                # Worker tests handoff return before writing ready; failure
                # poisons readiness and exits instead of running the pump.
                self.assertEqual(words[2] & 0xffff0000, 0x14400000)
                self.assertIn(0xad8d0b04, words)
                self.assertIn(jal(0x285a90), words)
                once = symbols['pfwe_handoff_once'] - base
                wait = symbols['pfwe_handoff_wait'] - base
                critical = struct.unpack_from('<' + 'I' * ((wait-once)//4), code, once)
                calls = [w for w in critical if w >> 26 == 3]
                self.assertEqual(calls, [jal(0x28d6a0), jal(0x28d6e8)])
                # No other calls, including scheduler/yield, in the critical
                # section; exactly one store to the native handler descriptor.
                self.assertEqual(critical.count(0xad0a0028), 1)
                self.assertIn(0x0000000f, critical)
                self.assertLess(critical.index(jal(0x28d6a0)), critical.index(0xad0a0028))
                self.assertLess(critical.index(0xad0a0028), critical.index(jal(0x28d6e8)))


if __name__ == '__main__':
    unittest.main()
