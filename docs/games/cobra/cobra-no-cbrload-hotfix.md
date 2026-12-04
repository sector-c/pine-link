> Historical note: standalone `cabinet_*` preparation/migration commands were removed from the maintained codebase; use explicitly configured PCSX2 profiles.

# Cobra CBRLOAD-free hotfix qualification

The default Cabinet Manager path reads the existing PS2-format Cobra dongle in
memory, identifies the exact original EX or JP executable by its existing pinned
SHA-256, verifies the existing pinned native checksum-table hash, and validates
both SRAM records. It never writes or executes an extracted ELF or distributes
game data. Runtime fingerprint, role and ownership checks remain unchanged.
Unknown, modified, malformed or mixed-revision dongles fail closed. This narrow
reader supports root CBRLOAD files with 512-byte or 528-byte pages and two pages
per cluster; other layouts remain unqualified. The old separately supplied ELF
argument remains an optional research compatibility route, not the default.

Prepare a stopped independent pair, preview first:

    python cabinet_prepare.py --emulators "C:/Arcade/Left/pcsx2x6.exe" "C:/Arcade/Right/pcsx2x6.exe" --manifest "D:/Cobra/NM00021.acgame"

Add --manifest-pcb2 for a separately initialized/calibrated SRAM. A single
manifest deliberately uses one source SRAM for both copies. Add --prepare
--confirm-inactive after preview. Existing supported settings and original
assets are preserved by the existing copy-only provisioner; this does not
qualify every custom emulator setting.

Readiness:

    python cabinet_launch.py --confirm-experimental-launch

Experimental gameplay, only after readiness passes:

    python cabinet_launch.py --confirm-experimental-launch --relay --confirm-experimental-relay --seconds 180

## Acceptance gate (not yet satisfied)

Synthetic tests exercise both revision identities, two page layouts, fragmented
FAT, corruption, mixed revisions, distinct SRAM calibration preservation, source
byte equality, repeated offline launch planning and migration without an ELF.
They patch the expected digests to artificial fixtures; they do not prove the
real dongle layout or live gameplay.

For each EX and JP on actual Windows PCSX2x6, use a trusted original local
dongle, boot normally with no extra CBRLOAD, verify complementary native roles
and actual paired play, stop both owned processes, and repeat with the same
private persistent profiles. Verify SRAM checksums before/after and confirm
native calibration/controls and original source file hashes. Record exact
emulator build, game revision, both runs and evidence. A failed startup or
uncertain cleanup must not be bypassed. Native Windows and restart qualification
remain mandatory before declaring the managed gameplay path production-ready.

## Development integration scope (2026-11-29)

The maintainer requested landing the CBRLOAD-free preparation and validation changes separately from native Windows gameplay integration. Original EX/JP dongle verification and byte-identical SRAM preparation versus the legacy ELF path, repeated offline launch planning, migration and rejection checks passed in the local PR #27 qualification checkpoint. See [the qualification discussion](https://github.com/sector-c/pine-link/pull/27#issuecomment-7260844630) for test provenance and limitations. The existing Linux EX opt-in research relay was independently requalified from fresh cabinets on main. Native Windows ownership, actual managed Pair Play, persistent restart, JP gameplay and shutdown remain unqualified; the integration does not waive those production release gates or enable the Windows phase-89 integration. CBRLOAD is optional, not distributed.
