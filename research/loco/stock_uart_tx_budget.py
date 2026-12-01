# SPDX-License-Identifier: GPL-3.0-only
"""PINE-only Cobra EX IOP UART TX-budget workaround for stock PCSX2x6.

The original game's 16550 transmitter sends at most 16 bytes per invocation,
expecting a TX-empty hardware interrupt to resume. PCSX2x6 v0.2.22 does not
assert that interrupt. On a *disposable, verified original Cobra EX guest*,
increasing the original IOP code's budget to 255 bytes allows its existing
send routine to finish queued packets without the missing IRQ.

This does not forge UART frames, modify emulator binaries, touch guest queue
cursors, or alter C1231LR responses. It IS a guest-code change, made through
the sole hub-leased PINE client. Never use on unidentified or JP code.
"""

IOP = 0xBC000000
# Independently disassembled original IOP RAM (CBR2 EX, stock PCSX2x6).
# Keep function return semantics consistent with enlarged original budget.
# original 0x5efac: addiu $t0,$zero,16  -> addiu $t0,$zero,255
# original 0x5efc8: addiu $v1,$zero,16  -> addiu $v1,$zero,255
# original 0x5f05c: slti  $v0,$t0,16    -> slti  $v0,$t0,255
GUARDED_WORDS = (
    (IOP + 0x05EFAC, 0x24080010, 0x240800FF),
    (IOP + 0x05EFC8, 0x24030010, 0x240300FF),
    (IOP + 0x05F05C, 0x29020010, 0x290200FF),
)


class TxBudgetRejected(RuntimeError):
    """The original unmodified guest cannot be safely authorized for patching."""


class IopTxBudget:
    """One-shot, exact-code, per-guest-generation experimental workaround."""

    def __init__(self, profile_id):
        if profile_id != 'cobra.ex':
            raise TxBudgetRejected('IOP TX workaround only qualified for Cobra EX')
        self.profile_id = profile_id
        self.installed = False

    @staticmethod
    def _addresses():
        return tuple(address for address, _, _ in GUARDED_WORDS)

    def install(self, peer):
        """Validate all originals *before* writing. Never replay a partial commit.

        Caller must already own the exact PINE lease, verify original guest
        code, check fresh RX cursors, and fence the emulator process identity.
        """
        if self.installed:
            raise TxBudgetRejected('IOP UART workaround cannot install twice')
        actual = tuple(peer.words(self._addresses()))
        originals = tuple(original for _, original, _ in GUARDED_WORDS)
        if actual != originals:
            raise TxBudgetRejected('unknown or already-modified Cobra IOP TX code')
        edits = tuple((addr, patched) for addr, _, patched in GUARDED_WORDS)
        # Word writes are not atomic. If a write raises or verification fails,
        # terminate the reader lease; NEVER retry or guess which words landed.
        peer.write_words(edits)
        if tuple(peer.words(self._addresses())) != tuple(
                patched for _, _, patched in GUARDED_WORDS):
            raise TxBudgetRejected('IOP UART TX budget commit not verifiable')
        self.installed = True

    def verify(self, peer):
        """Detect VM reset, module reload, conflicting patch or code corruption."""
        if not self.installed:
            raise TxBudgetRejected('uninstalled IOP TX workaround')
        if tuple(peer.words(self._addresses())) != tuple(
                patched for _, _, patched in GUARDED_WORDS):
            raise TxBudgetRejected('IOP UART TX code changed; invalidate guest lease')
        return True
