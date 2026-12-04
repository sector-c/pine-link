> Historical note: standalone `cabinet_*` preparation/migration commands were removed from the maintained codebase; use explicitly configured PCSX2 profiles.

# WIN-06 Windows profile isolation (candidate)

Based on WIN-05 commit bd53cba8. No change to production managed-launch or
writable relay admission. GitHub Actions are not enabled by this change.

## Everyday-use candidate: persistent cabinet groups

Persistent groups are an optional legacy Windows managed-profile model; the former Cobra-only `cabinet_prepare.py` and `cabinet_launch.py` utilities have been removed. The normal PiNE.LINK discovery hub and protocol adapters require no managed cabinet group. See [portability audit](../../project/portable-first-project-audit.md).

### Preferred: register existing independent cabinet profiles (zero copy)

For already configured independent PCSX2/PCSX2x6 profiles, no emulator data
needs to be copied. Place or retain them as direct children of a common
trusted, private group directory. The registration candidate requires that
the root and each profile already pass the Windows private-DACL checks;
it does not silently change ACLs, move directories or repair a shared layout.
Enable PINE and set distinct slots in the emulator's own configuration
before registering. Shut down those instances before registration and
launch only through the managed group thereafter.

    python tools/windows_cabinets.py register --parent "C:\PiNE\Cabinets" --name cobra-pair --emulator "C:\Emulators\PCSX2x6" --cabinet "C:\PiNE\Cabinets\cobra-pair\Left" "C:\PiNE\Cabinets\cobra-pair\Left\game\cobra.acgame" --cabinet "C:\PiNE\Cabinets\cobra-pair\Right" "C:\PiNE\Cabinets\cobra-pair\Right\game\cobra.acgame" --confirm-inactive-profiles

Registration creates only group metadata and lock files. It does not copy,
rewrite, or delete existing INIs, BIOS, media, SRAM, cards, or manifests.
The run command below reuses this group and its configured PINE slots,
without rewriting its INI. It can create small private runtime directories
if absent. The same crash marker, group lease and native ownership gates
apply. Existing profiles not satisfying the supported common-root and
isolation contract remain unsupported by this zero-copy managed path.
External retail disc files can be shared when treated as read-only by the
emulator. Arcade manifests and their writable assets must still be local
to each independent profile; shared arcade media paths are unqualified.

### Fallback: provision once from inactive templates

Create a group once from inactive templates. For example (Windows):

    python tools/windows_cabinets.py init --parent "C:\PiNE\Cabinets" --name cobra-pair --emulator "C:\Emulators\PCSX2x6" --cabinet "C:\Templates\Cobra1" "C:\Templates\Cobra1\game\cobra.acgame" --cabinet "C:\Templates\Cobra2" "C:\Templates\Cobra2\game\cobra.acgame" --confirm-inactive-templates

For an external retail ISO or CHD, repeat `--seed-file RELATIVE_FILE` on
`init` to copy only `inis/PCSX2.ini` and explicitly selected existing files
from each template (for example `memcards/card.ps2` and the required BIOS
files). Unselected saves, media, and other files are not copied. This is an
opt-in selection, not automatic determination of the emulator's required
files. Missing or unsafe seed paths and arcade selective provisioning are
refused. Without `--seed-file`, the full-template compatibility fallback
remains available. Runtime directories and stale PiNE.LINK metadata are
excluded from the copy.

The parent must exist. Cabinet templates may be identical or separately
initialized for their native cabinet IDs and calibration. Initialization
never overwrites an existing group. Subsequent launches need only:

    python tools/windows_cabinets.py run --parent "C:\PiNE\Cabinets" --name cobra-pair

The stored emulator and game paths are used; no template is copied or opened
again. SRAM, dongles, cards, BIOS/NVRAM, configuration, calibration and logs
remain in each cabinet directory after shutdown. CTRL+C stops only the owned
cohort and preserves all profiles. A failed cabinet stops the cohort rather
than silently adopting a new process. Actual PINE slots are printed after
ownership verification. Add --fixed-ports to reuse the slots in the existing
INI files, with the same listener and peer checks. With automatic ports the
current slot can change between launches. Automatic INI edits are not used
for registered existing profiles.

A separate exclusive group lease prevents two persistent launchers from
running the same group. Individual cabinet leases are still required and
held through confirmed Job Object disposal. A run marker is flushed before
starting any child and removed only after all jobs and leases are confirmed
closed. A supervisor crash or unconfirmed disposal leaves the marker and
blocks the next launch. Do not bypass the persistent launcher with the
older qualification CLI for these groups.

After a full Windows restart (not sleep or hibernation), and only if no
emulator has subsequently been started using that group, the operator may
explicitly clear the marker:

    python tools/windows_cabinets.py recover --parent "C:\PiNE\Cabinets" --name cobra-pair --confirm-rebooted-and-inactive

This is operator confirmation, not automated boot-generation proof. It
never deletes cabinet data. Power-loss durability and native crash cleanup
remain to be qualified. A malformed or partially initialized group is never
automatically adopted. Keep it for inspection and choose a new group name.

The group stores a fixed cabinet-to-game mapping. A separate named group
can be created for a different game or topology. Game switching, GUI
selection and production HubManager integration are not implemented here.
Retail optical images outside templates are shared; arcade media and BIOS
files are still copied **once** at initialization. PCSX2x6 resolves arcade
media relative to its game configuration, so sharing that media via links
is deliberately not enabled until the exact build's effective paths and
read-only behavior are qualified. No media is recopied each launch.

This launcher is a supervised observation-only development candidate; it
does not start the PiNE.LINK relay or enable production Windows gameplay.

## Disposable provisioning and qualification

Use an inactive, trusted, independently initialized PCSX2 or PCSX2x6 template.
An existing trusted local parent is required. Each cabinet receives a fresh
protected-DACL directory under a unique generated group; an existing directory
is never adopted. The source may be reused as a template for multiple cabinets.
Files are copied into new file objects, not hard-linked. Volatile root logs,
caches and temporary folders are not copied; private runtime directories and
environment overrides are created. The source is not edited, and no source
tree is deleted.

The template must contain inis/PCSX2.ini with an EmuCore section. Folder
settings must use unambiguous relative Windows paths. Memory-card filename
settings and game-specific INIs are checked as well. PINE is enabled in each
copy and WIN-04 reserves distinct loopback ports at actual launch. Ports in a
preflight-only report are provisional. The WIN-05 cohort uses the existing
native exclusive CreateFileW lock with zero sharing, not a second competing
LockFileEx lock protocol. It keeps these leases until disposal is confirmed.

Use a local ISO/CHD for retail. A common external retail disc image is allowed;
the exact emulator must treat it as read-only. For PCSX2x6, put the .acgame
manifest and its game-side assets within the template, including any subdir
containing SRAM, boot ELF and media. Store dongles/cards in the template's
profile memory-card directory. A complete separate copy is made for every
cabinet, including the arcade media; this can require considerable disk space.
No SRAM language, cabinet identity or initialization state is silently edited.
If two templates need different native cabinet settings, prepare them separately.
The manifest's known file fields must be simple local filenames; external
arcade manifests are refused even in explicit WIN-02/WIN-05 preflight.

For example, run this on Windows from the repository:

    python tools/win06_qualify.py --emulator "C:\Emulators\PCSX2" --parent "C:\PiNE\Runs" --cabinet "C:\PiNE\Template" "D:\Games\GT3.iso" --cabinet "C:\PiNE\Template" "D:\Games\GT3.iso" --confirm-inactive-templates

Add --launch to actually launch the owned cohort and verify TCP ownership.
Add --exercise-restart to test one cabinet's independent restart. Add
--discard-generated-profiles only if the generated data is expendable.
Generated data is retained by default; failed or uncertain launches are
retained even with the discard option. No existing template is ever discarded.
Cleanup checks the generated root's original identity, rejects unsafe entries,
and retries transient permission errors without forcing permissions or
deleting outside the generated root. Incomplete provisioning is retained for
diagnosis. Never reuse a group after supervisor crash without confirming the
old process trees are gone.

## Isolation scope

- Independent configuration, BIOS/NVRAM, cards, arcade manifest/game-side
  files and writable profile contents; no linking or copy of source ACLs.
- Refusal of hard links, symbolic links, junctions, other reparse points,
  ambiguous Windows components, nested/overlapping profiles, and game paths
  into another cabinet's writable root.
- Full tree scan before launch and again under the existing cohort leases.
  Trusted parent and an inactive trusted source are mandatory. This is not a
  defense against a malicious process with the same user's privileges.
- Private TEMP, TMP, APPDATA and LOCALAPPDATA overrides are a candidate
  isolation aid, not proof of all emulator/Qt effective write destinations.
  The exact emulator binary, per-game configuration, extra plugins, OS known
  folders, input profiles and native arcade persistence must be tested.
- No automatic cleanup of abandoned groups after supervisor failure.
  No new production profile management or writable admission capability.

The upstream arcade file layout is documented at
https://ps2homebrew-arcade.github.io/pcsx2x6/game_config/ .

## Qualification

    python -m unittest tests.test_win06_persistent_profiles tests.test_win06_profiles tests.test_windows_profile tests.test_windows_launch tests.test_windows_cohort tests.test_win05_supervision -v
    python -m unittest discover -v

The WIN-06 tests cover copied file independence, paths and game configuration,
source preservation, cleanup gating and replacement detection, and native
Windows lock contention/junction rejection. Linux regression on the uploaded
snapshot e868d1a: 704 collected, 690 passed, 14 native-Windows skips.
After adding selective retail seed provisioning and nested-group refusal,
706 collected, 692 passed, 14 native-Windows skips. Focused suite: 56
collected, 49 passed, 7 native-Windows skips. The changed source/test blobs
were verified against the GitHub commits. Native Windows and live emulator
qualification remain outstanding.

Native acceptance additionally requires actual PCSX2 and PCSX2x6 runs with
two or more distinct profiles, observed unique PINE ownership, per-cabinet
card/SRAM/dongle/log writes in the intended trees, unchanged source hashes,
verified disposal, and no shared writes outside those trees. Qualification
does not establish linked gameplay or authorize guest writes.

Persistent-group tests additionally cover re-opening without resetting saved
state, shared retail discs, group lease contention, dirty-marker recovery,
startup failure, uncertain cleanup, and native private ACL/lease checks.
The Linux-compatible cases passed in the regression above.

Zero-copy registration tests cover existing file bytes and identities, fixed
PINE slots, duplicate-port refusal, and normal cleanup. The Linux-compatible cases passed in the regression above.
Selective provisioning tests cover exact file selection, retained source bytes,
shared external retail images, and refusal of unsafe/missing seeds and arcade inputs.
