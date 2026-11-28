"""Synthetic and offline tests for the original-code RPC boundary audit."""
import copy
import json
from pathlib import Path
import struct
import tempfile
import unittest
from research.gt3.hook_audit import (
    AuditRejected, ORIGINAL_IMAGE_BASE, ORIGINAL_IMAGE_BYTES, RPC_TARGETS,
    THREAD_SYSCALL_ANCHORS, _jal, audit, load_original_core,
)

PLAN = json.loads((Path(__file__).resolve().parents[1] / 'research/gt3/native-patch-plan.json').read_text())


def sample():
    image = bytearray(ORIGINAL_IMAGE_BYTES)
    def put(address, word):
        struct.pack_into('<I', image, address - ORIGINAL_IMAGE_BASE, word)
    for address, word in THREAD_SYSCALL_ANCHORS.items():
        put(address, word)
    for entry in PLAN['changes']:
        put(int(entry['address'], 16), int(entry['original'], 16))
    put(0x00271000, _jal(RPC_TARGETS['rpc_call'], 0x00271000))
    put(0x00271004, _jal(RPC_TARGETS['rpc_check'], 0x00271004))
    return image


class HookAuditTests(unittest.TestCase):
    def test_original_plan_scoped_not_global(self):
        out = audit(sample(), PLAN)
        self.assertEqual(out['original_changes_verified'], 17)
        self.assertEqual(out['driver_scoped_calls'], {'rpc_call': 7, 'rpc_check': 4})
        self.assertEqual(out['other_sif_calls_must_remain_original'], {'rpc_call': 1, 'rpc_check': 1})
        self.assertFalse(out['safe_to_install'])

    def test_rejects_changed_original_word(self):
        image = sample()
        struct.pack_into('<I', image, 0x26E8F0 - ORIGINAL_IMAGE_BASE, 0)
        with self.assertRaisesRegex(AuditRejected, 'original instruction mismatch'):
            audit(image, PLAN)

    def test_rejects_wrong_thread_syscall_abi(self):
        image = sample()
        struct.pack_into('<I', image, 0x285A90 - ORIGINAL_IMAGE_BASE, 0)
        with self.assertRaisesRegex(AuditRejected, 'thread wrapper'):
            audit(image, PLAN)

    def test_rejects_extra_hook_outside_driver(self):
        p = copy.deepcopy(PLAN)
        p['changes'][0]['address'] = '0x00271000'
        with self.assertRaisesRegex(AuditRejected, 'out-of-driver SIF hook'):
            audit(sample(), p)

    def test_rejects_duplicate_hook(self):
        p = copy.deepcopy(PLAN)
        p['changes'][1] = copy.deepcopy(p['changes'][0])
        with self.assertRaisesRegex(AuditRejected, 'duplicate patch'):
            audit(sample(), p)

    def test_rejects_missing_unrelated_sif_calls(self):
        image = sample()
        struct.pack_into('<I', image, 0x271000 - ORIGINAL_IMAGE_BASE, 0)
        with self.assertRaisesRegex(AuditRejected, 'missing non-driver'):
            audit(image, PLAN)

    def test_rejects_wrong_core_digest_before_parsing(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / 'CORE.GT3'
            p.write_bytes(b'wrong core')
            with self.assertRaisesRegex(AuditRejected, 'SHA-256 mismatch'):
                load_original_core(p, PLAN['original_sha256'])

    def test_rejects_mips_out_of_region_jump(self):
        with self.assertRaisesRegex(AuditRejected, '256 MiB region'):
            _jal(0x10000000, 0x0026E8F0)


if __name__ == '__main__':
    unittest.main()
