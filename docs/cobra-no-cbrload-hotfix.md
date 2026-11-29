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

## Original-file evidence and remaining native Windows acceptance

Synthetic tests exercise both revision identities, two page layouts, fragmented
FAT, corruption, mixed revisions, distinct SRAM calibration preservation, source
byte equality, repeated offline launch planning and migration without an ELF.
The synthetic tests patch expected digests to artificial fixtures. Separately,
the pinned original reader was verified against both user-supplied EX and JP
original dongles; stock Linux PCSX2x6 EX and JP passed native readiness and
relay after fresh starts with complementary roles and valid SRAM checksums.
The separate original EX *Linux research* relay later defeated Cyberwolf,
displayed AREA 1 CLEAR on both cabinets and entered live Area 2; see the
[full original gameplay report](../reports/cobra-ex-area1-to-area2-qualification-2026-11-29.md).
**That long run did not exercise the Windows Cabinet Manager launcher.**

For each EX and JP on actual Windows PCSX2x6, use a trusted original local
dongle, boot normally with no extra CBRLOAD, verify complementary native roles
and actual paired play, stop both owned processes, and repeat with the same
private persistent profiles. Verify SRAM checksums before/after and confirm
native calibration/controls and original source file hashes. Record exact
emulator build, game revision, both runs and evidence. A failed startup or
uncertain cleanup must not be bypassed. Native Windows and restart qualification
are mandatory before merging this hotfix per maintainer request.

### Integrated native Windows launch option

After a passing read-only owned readiness test, the EX-only opt-in path is:

    python cabinet_launch.py --group "C:/PiNE/pine_cabinets" --confirm-experimental-launch --relay --confirm-experimental-relay --experimental-ex-phase89-barrier --seconds 180

The explicit EX phase-89 policy is selected after verifying the prepared group
revision, before starting either owned emulator, and is passed to the already
process-owned Cobra worker after native fingerprint/readiness checks. A parent
shell environment variable cannot enable the barrier without this flag.
The flag is rejected for JP, read-only qualification and mixed/unrecognized
revisions. All original source files remain untouched, and the legacy
`--cbrload` input is optional, not needed for this path.

Native Windows process ownership, loss/restart fault handling and safe shutdown
remain independent acceptance gates. The long Linux Area 2 run exposed a
post-success research-relay SIGINT cleanup failure, tracked in
[issue #25](https://github.com/sector-c/pine-link/issues/25). This Windows
integration is **implemented but not native-Windows-playtest-qualified**.
