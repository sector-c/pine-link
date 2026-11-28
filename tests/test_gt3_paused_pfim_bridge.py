"""Synthetic-only failure tests. Never launches PCSX2 or uses a PINE socket."""
import struct
import unittest

from research.gt3.hook_audit import AuditRejected
from research.gt3.paused_pfim_bridge import (
    PFIM_REAL_SITES, BridgeState, PausedRealPfimBridge)
from research.gt3.paused_sif_transaction import HookFault
from tests.test_gt3_paused_sif_transaction import FakePine
from tests.test_gt3_sif_passthrough import PLAN, synthetic_elf


def guest_with_rpc(base=0x01801000, *, mangled=False, no_symbol=False):
    raw = bytearray(synthetic_elf(base))
    # The existing synthetic ELF has free code space from +0x200, a STRTAB
    # at 0x500, SYMTAB at 0x700, ELF section table at 0x800.
    sym_sh, str_sh = 0x800 + 40, 0x800 + 80
    st_size = struct.unpack_from('<I', raw, str_sh + 20)[0]
    sy_size = struct.unpack_from('<I', raw, sym_sh + 20)[0]
    if not no_symbol:
        raw[0x500 + st_size:0x500 + st_size + 9] = b'rpc_call\0'
        raw[0x700 + sy_size:0x700 + sy_size + 16] = struct.pack(
            '<IIIBBH', st_size, base + 0x200, 0, 0, 0, 1)
        struct.pack_into('<I', raw, str_sh + 20, st_size + 9)
        struct.pack_into('<I', raw, sym_sh + 20, sy_size + 16)
    mb = base + 0x1000
    code = [0x3C0C0000 | (mb >> 16)]
    if mb & 0xFFFF:
        code.append(0x358C0000 | (mb & 0xFFFF))
    code.extend((0x8D8D0B0C, 0x15A00005, 0,
                 0x3C0D004A, 0x35ADB1A8))
    if mangled:
        code[1 if not mb & 0xFFFF else 2] ^= 0x00010000
    for i, w in enumerate(code):
        struct.pack_into('<I', raw, 0x80 + 0x200 + 4*i, w)
    for i, w in enumerate((0xAD800000, 0xAD800000,
                            0x8D8D0014, 0x8D8D0014)):
        struct.pack_into('<I', raw, 0x80 + 0x2C0 + 4*i, w)
    return bytes(raw)


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.base = 0x01801000
        self.elf = guest_with_rpc(self.base)
        self.guest = FakePine(self.elf, self.base)
        self.bridge = PausedRealPfimBridge(
            self.guest, self.elf, PLAN, allow_disposable_writes=True)

    def test_two_real_controls_nine_original_sif_stubs(self):
        out = self.bridge.install()
        self.assertEqual(out['other_original_sif_passthrough_sites'], 9)
        self.assertEqual(out['real_game_pfim_sites'],
                         list(map(hex, PFIM_REAL_SITES)))
        self.assertEqual(self.bridge.state, BridgeState.ACTIVE)
        self.assertFalse(out['native_free_allowed'])
        self.assertFalse(out['ee_jit_cache_coherent'])
        self.assertEqual(len(self.guest.writes), 13)
        for i, (address, old, transparent, counter) in enumerate(self.bridge.hooks):
            expected = (self.bridge.replacements[i] if address in PFIM_REAL_SITES
                        else transparent)
            self.assertEqual(self.guest.mem[address], expected)
        result = self.bridge.restore()
        self.assertEqual(result['original_sif_sites_restored'], 11)
        self.assertFalse(result['native_free_allowed'])
        self.assertEqual(self.bridge.state, BridgeState.RESTORED)
        self.assertEqual(tuple(self.guest.mem[h[0]] for h in self.bridge.hooks),
                         tuple(h[1] for h in self.bridge.hooks))

    def test_busy_request_blocks_install_before_guest_writes(self):
        self.guest.mem[self.base + 0x1000] = 1
        with self.assertRaisesRegex(HookFault, 'not idle'):
            self.bridge.install()
        self.assertEqual(self.guest.writes, [])
        self.assertEqual(self.bridge.state, BridgeState.FAULTED)

    def test_busy_request_blocks_restoration_without_writes(self):
        self.bridge.install()
        count = len(self.guest.writes)
        self.guest.mem[self.base + 0x1000] = 1
        with self.assertRaisesRegex(HookFault, 'not idle'):
            self.bridge.restore()
        self.assertEqual(len(self.guest.writes), count)
        self.assertEqual(self.bridge.state, BridgeState.FAULTED)
        self.guest.mem[self.base + 0x1000] = 0
        with self.assertRaises(HookFault):
            self.bridge.restore()

    def test_unexpected_original_driver_instruction_blocks_all_writes(self):
        self.guest.mem[PFIM_REAL_SITES[0]] = 0
        with self.assertRaisesRegex(HookFault, 'call-site'):
            self.bridge.install()
        self.assertEqual(self.guest.writes, [])
        self.assertEqual(self.bridge.state, BridgeState.FAULTED)

    def test_prologue_change_detected_before_constructor_completes(self):
        bad = guest_with_rpc(self.base, mangled=True)
        with self.assertRaisesRegex(AuditRejected, 'cooperative PFIM'):
            PausedRealPfimBridge(FakePine(bad, self.base), bad, PLAN,
                                 allow_disposable_writes=True)

    def test_missing_rpc_symbol_refused(self):
        bad = guest_with_rpc(self.base, no_symbol=True)
        with self.assertRaisesRegex(AuditRejected, 'missing guest symbols'):
            PausedRealPfimBridge(FakePine(bad, self.base), bad, PLAN,
                                 allow_disposable_writes=True)

    def test_relocated_arena_not_hardcoded(self):
        base = 0x01D205C0
        elf = guest_with_rpc(base)
        guest = FakePine(elf, base)
        bridge = PausedRealPfimBridge(
            guest, elf, PLAN, allow_disposable_writes=True)
        self.assertEqual(bridge.install()['allocation'], hex(base))
        self.assertEqual(bridge.restore()['original_sif_sites_restored'], 11)

    def test_wrong_guest_identity_does_not_modify_code(self):
        self.guest.state = (('pbpx-95503', 'ffffffff', '1.10'), 1)
        with self.assertRaises(HookFault):
            self.bridge.install()
        self.assertEqual(self.guest.writes, [])

    def test_unconfirmed_second_phase_write_faults_irreversibly(self):
        original = self.guest.write_words
        def interrupted(pairs):
            pairs = list(pairs)
            if len(pairs) == 2:
                original(pairs[:1])
                raise OSError('PINE second JAL write lost')
            original(pairs)
        self.guest.write_words = interrupted
        with self.assertRaisesRegex(OSError, 'lost'):
            self.bridge.install()
        self.assertEqual(self.bridge.state, BridgeState.FAULTED)
        self.assertEqual(tuple(self.guest.mem[h[0]] for h in self.bridge.hooks),
                         tuple(h[1] for h in self.bridge.hooks))
        with self.assertRaises(HookFault):
            self.bridge.install()

    def test_legacy_guest_without_completion_retirement_refused(self):
        bad = bytearray(self.elf)
        for i in range(0x80, 0x480, 4):
            word = struct.unpack_from('<I', bad, i)[0]
            if word in (0xAD800000, 0x8D8D0014):
                struct.pack_into('<I', bad, i, 0)
        with self.assertRaisesRegex(AuditRejected, 'completed PFIM NOWAIT'):
            PausedRealPfimBridge(FakePine(bytes(bad), self.base),
                                 bytes(bad), PLAN, allow_disposable_writes=True)


if __name__ == '__main__':
    unittest.main()
