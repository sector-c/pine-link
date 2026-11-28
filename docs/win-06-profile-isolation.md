# WIN-06 Windows profile isolation (candidate)

Based on WIN-05 commit bd53cba8. No change to production managed-launch or
writable relay admission. GitHub Actions are not enabled by this change.

## Provisioning and qualification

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

    python -m unittest tests.test_win06_profiles tests.test_windows_profile tests.test_windows_launch tests.test_windows_cohort tests.test_win05_supervision -v
    python -m unittest discover -v

The WIN-06 tests cover copied file independence, paths and game configuration,
source preservation, cleanup gating and replacement detection, and native
Windows lock contention/junction rejection. At initial commit the source
changes and tests are unexecuted in this environment; obtain a complete branch
snapshot for Linux regression and execute the native subset on Windows.

Native acceptance additionally requires actual PCSX2 and PCSX2x6 runs with
two or more distinct profiles, observed unique PINE ownership, per-cabinet
card/SRAM/dongle/log writes in the intended trees, unchanged source hashes,
verified disposal, and no shared writes outside those trees. Qualification
does not establish linked gameplay or authorize guest writes.
