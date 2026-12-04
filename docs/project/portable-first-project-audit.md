> Historical note: standalone `cabinet_*` preparation/migration commands were removed from the maintained codebase; use explicitly configured PCSX2 profiles.

# Portable-first project compatibility audit — 2026-11-28

## Scope and evidence

Reviewed the `sector-c/pine-link` main Git tree rooted at
`f0fcc521920c570404068649664152a33a39d77f`: the recursive tree was
complete (327 entries including directories, 311 tracked files, and 102
test files). Inspected current launch/configuration/provisioning, Windows
ownership and profile isolation, Linux backends, GT3 and Cobra managed
entry points, protocol lookup, release documentation, Git ignore rules and
representative tests. This is a portability-focused source audit, **not** a
line-by-line validation of all game algorithm implementations.

The three current pathways are distinct and must remain so:

| Path | Code | Effect of portable-first decision | Disposition |
|---|---|---|---|
| Ordinary TC2/TC3/SS2 | pine_link.py, pine_config.py, pine_sol.py, protocol_registry.py, hub/config.py | Default pine_link.ini and protocol directory already resolve from the script/config location. Explicit CLI paths remain relative to shell CWD. | No engine changes needed |
| Linux GT3 | research/gt3/managed_cli.py, hub/gt3_cli.py, platforms/linux.py | Requires explicit PCSX2 executable, ISO and separate disposable -datapath profiles. Moving these paths needs new CLI args; this is not the Cobra Cabinet Manager. | Preserve current Linux ownership contract |
| Linux Cobra | research/cobra_managed.py | Explicit disposable cabinet layouts; distinct from Windows portable copies. | Preserve until a separate reviewed integration |
| Legacy Windows | platforms/windows_launch.py, windows_profiles.py, windows_persistent_profiles.py, windows_cohort.py; tools/windows_cabinets.py | Explicit -datapath profiles, single registered executable, private DACLs and strict local assets; profile-group JSON may contain absolute paths. | Do not silently rewrite or migrate legacy groups |
| Cobra portable Windows | cabinet_preflight.py, cabinet_prepare.py, cabinet_launch.py, cobra_sram.py | Schema 2 stores relative cabinet references; same-volume CHD reference relative, cross-volume absolute; --media explicit SHA-256 verified relocation. Owned launch creates per-run absolute manifests. | Keep isolated explicit experiment |

## Corrected during this audit

1. The preparation copy previously retained the source PCSX2 UI's
   MainWindowGeometry and MainWindowState. On a portable move to a different
   monitor those bytes can restore unusable/off-screen window positions.
   Generated INIs now omit only those location-sensitive UI fields.
2. Cobra's Windows launcher previously required --evidence, encouraging
   testers to use cwd-relative output paths. A new unique pine_evidence_*
   directory beside cabinet_launch.py is now the default, while explicit
   --evidence continues working. Existing directories are never adopted.
3. README and launch/preparation docs now describe the *current* Cabinet
   Manager alongside the unchanged legacy paths and accurately state the
   Windows qualification limitations. Prior documentation still called this
   an unmerged branch and undercounted tests.

## Confirmed compatibility rules

- Both source emulator installations and original game library remain
  read-only during copy-only provisioning; source users must stop emulator
  processes. No automatic installation of BIOS, original ELF or CBRLOAD.
- Each new group is prefixed pine_; filenames PCSX2 requires unchanged
  reside within that private group. Git ignores default generated cabinet
  and evidence paths. An arbitrary custom output location must be excluded
  separately from Git.
- Original CHD remains external; prepared manifests use same-volume
  relative paths or otherwise absolute paths, while owned launches bind a
  verified absolute CHD path in a newly generated manifest. --media only
  permits matching the original CHD SHA-256; no filename-based discovery.
- An active run marker must not be cleared merely to make the application
  launch. Group and cabinet private ACL/ownership checks remain mandatory.
- The existing hub topology, node routing, PINE client and packet engines
  have no direct dependency on the generated Cobra file layout. Altering
  them is unnecessary and would broaden risk.
- Neither the legacy Windows group format nor GT3 Linux profiles have been
  automatically migrated. Users should not assume schema 2 portability
  applies to those modes.

## Unresolved release/qualification gates

1. **Native Windows and volume permissions.** New cabinet folders require
   protected Windows DACLs and trustworthy file identities. Moving/copying
   to a different NTFS volume, account or an exFAT/FAT filesystem may lose
   these properties. The launcher must fail closed. A separate qualified
   copy-only migration/reprovision workflow is needed for cross-PC use.
2. **True full-settings portability.** Cabinet preparation copies selected
   input, graphics, audio and UI sections and a bounded set of program
   files. Per-game INIs, extra plugins, texture packs and some emulator
   tuning are not migrated. A native runtime inventory and user-visible
   unsupported-settings report remain to be built.
3. **Media/guest qualification.** Full CHD SHA-256 checks do not prove
   concurrent native Windows opens or cooperative eligibility. Exact
   CBRLOAD/dongle relation, SRAM persistence and graceful shutdown remain
   open.
4. **GT3 and legacy modes.** The existing explicit-path launchers preserve
   their functionality but do not gain automatic relocatable cabinet
   manifests. Any future common manager should retain their separate
   ownership/phase contracts.
5. **Testing.** Run the full repository suite and native Windows matrix
   before declaring portable support, including new PC/account/drive-letter
   cases, case-insensitive path aliases, CHD read sharing, crash/recovery,
   guest SRAM save/reload and repeated co-op play.

## Tests performed

The focused Cobra Cabinet Manager suite passed **29/29** on Linux
(`python -m unittest discover -s tests -v` against the checkpoint files).
This includes read-only preflight, private file generation, unchanged
originals, complementary synthetic SRAM roles, media digest relocation,
schema 1 compatibility, Windows orchestration mocks, rejection behavior and
script-relative defaults invoked from an unrelated working directory.
`python -m compileall` passed for that checkpoint. Source/test Git blob
SHA-1 values were compared against the locally tested versions before
publishing.

These are synthetic assets and mocks, not actual Windows jobs, game boot
or linked gameplay. The complete main checkout was unavailable locally
because direct GitHub cloning from the execution container could not
resolve github.com; source retrieval and commit verification used the
connected GitHub repository interface. **No full-main unittest run or native
Windows test is claimed.** The GitHub Actions run collection provided no
run evidence during this audit.
