# CM01: Launch-in-place capability audit (initial)

**Scope update (roadmap revision 3):** [Local multiplayer roadmap](../LOCAL_MULTIPLAYER_ROADMAP.md) supersedes any assumption that managed launching is mandatory for Cobra. CM01 remains necessary for safe managed GT3 launch and optional Cabinet Manager functionality; Cobra direct attachment is an independent P0 track. Existing source and experimental findings below are retained.

## Objective
Standalone play → complete emulator shutdown → PiNE.LINK preparation and cold boot → multiplayer → complete shutdown and cleanup → normal standalone cold boot. Preserve the same authoritative persistent storage and legitimate progress. No live mode switching.

## Observed main-branch implementation
- `cabinet_prepare.py:96–225,268–286`: copies executable, adjacent DLLs, selected runtime directories, BIOS and sidecars, dongle/card, boot ELF, prepared SRAM and generated INI/manifest; CHD embedding optional. This isolates portable runtime and writable data, not a networking requirement.
- `cabinet_launch.py:123–238`: prepared portable group validator requires generated marker, manifest names, local folders and SRAM role; launches executable from prepared group without -datapath. General registration must not weaken prepared-group validation.
- `cabinet_gt3.py:79–133`: external executable, copied BIOS/NVRAM and memory-card trees, selected INI, optional ISO. Preserve external executable strategy while replacing template copies with references to authoritative cabinet storage.
- `cabinet_migrate.py:69–150`: verified copy of stopped trusted Cobra snapshot. Retain as explicit migration only.
- `platforms/windows_profiles.py:79–191`: generated profile tree provisioning and configuration; retain for explicit isolated experiments.
- `platforms/windows_persistent_profiles.py:52–130`: initialize provisions copies; register_existing creates only metadata but requires common private group root, shared external executable, independent direct child profiles and preconfigured PINE. Extend registration rather than replace existing verified workflows.
- `platforms/windows_launch.py:60–150`: explicit data-path launcher rejects portable markers and overlapping installation/profile roots; Cobra NM00021 assumes root/PCSX2x6 child. Existing portable launch needs a separate strategy, not removal of these safeguards.
- `research/cobra_managed.py:298`: existing external executable launch with -datapath. Research path is not evidence that all forks accept the option.

## Capability matrix (provisional; evidence is PiNE.LINK source, not independent emulator verification)

| Capability | Standard PCSX2, exact build TBD | PCSX2x6 stock 0.2.22 | Other 2x6 forks |
| --- | --- | --- | --- |
| External executable + -datapath | Existing Windows launcher assumes support | Existing launcher documents appended PCSX2x6 child | Unknown |
| Native portable launch | Candidate; test required | Prepared portable launcher uses it | Unknown |
| portable.txt / portable.ini precedence | Manager prefers txt; emulator verification pending | Same manager assumption; verify | Unknown |
| -gamecfg | Unknown by version | Unknown | Unknown |
| .acgame | Not applicable to GT3 | Manager resolves arcade fields; emulator parser audit pending | Unknown |
| Independent persistent storage | Required; current copies or constrained registration | Required; current copies or constrained registration | Unknown |

## Storage resolution and write inventory
`cabinet_preflight.py:10–103` resolves manifest subdir relative to manifest parent; ELF and SRAM relative to that base; dongle/card relative to configured MemoryCards; BIOS relative to configured Bios. CHD may be externally referenced in this scanner; the explicit Windows launcher has stricter checks. Confirm actual emulator parser semantics before generalizing. The scanner enumerates BIOS, memory cards, snapshots, savestates, logs, cheats, patches, resources, cache, textures, input profiles, videos, debugger layouts/settings, game settings and covers. Add global INI, BIOS NVRAM sidecars, arcade SRAM, writable media and platform-specific locations to runtime inventory. Folder enumeration is not proof of every write location. Treat unknown writable paths as unqualified.

## Transaction boundary
Before launch: confirm cabinet inactive, resolve canonical writable paths, acquire ownership, journal original temporary settings, apply minimum changes. PINE enable/slot, pause behavior and Cobra persistent role settings are candidates for offline preparation; verify exact restart semantics per build. After complete process exit and final file writes: restore only temporary fields with validated checksums, preserving new scores, calibration and bookkeeping. Never restore an entire old save to undo a role change. Prefer nonpersistent launch overrides where available. Crash recovery must precede another managed launch; normal external launches after a crash need explicit handling and qualification.

## CM01 tracker
- [ ] CM01.01 Complete source audit (initial core modules inspected; entry-point call graph pending).
- [ ] CM01.02 Exhaustive copy inventory (initial major paths identified; repository-wide scan pending).
- [ ] CM01.03 Exhaustive scratch dependencies (initial validators identified; call graph pending).
- [x] CM01.04 Inspect supplied PCSX2 2.9.129 command-line and path source (other revisions unqualified).
- [ ] CM01.05 Inspect exact PCSX2x6 and derivative sources.
- [ ] CM01.06 Verify portable marker and command-line precedence against actual builds.
- [ ] CM01.07 Verify version-specific -datapath and -gamecfg.
- [ ] CM01.08 Verify actual .acgame parser and storage resolution.
- [ ] CM01.09 Complete filesystem write inventory with native tracing.
- [ ] CM01.10 Verify cold-boot configuration boundaries experimentally.
- [ ] CM01.11 Finalize capability matrix with version, source revision and test evidence.

No runtime code changed. No live tests performed. Do not merge as completed CM01 or enable in-place writes on the basis of this initial audit.


## Exact supplied emulator source audit (2026-11-30)

Source distributions recovered from project archives, not downloaded from an assumed upstream revision:
- PCSX2 2.9.129 ZIP SHA-256: `623107a631e5d1b4571875146991e8bc91334164cdc2231fabf89e2b0548586a`.
- PCSX2x6 0.2.22 tar.gz SHA-256: `0485682591a5463d2c0ad14a68588da988c6d29bb9c5c5ef0ad351762365d308`.

The archive hashes identify the inspected source snapshots, not any independently verified executable build.

| Capability | PCSX2 2.9.129 | PCSX2x6 0.2.22 | Other builds |
| --- | --- | --- | --- |
| -datapath | Supported; appends PCSX2 | Supported; appends PCSX2x6 | Unqualified |
| -portable / portable.ini / portable.txt | All enable portable mode | Same | Unqualified |
| Portable precedence | Overrides custom path | Same | Unqualified |
| Non-AppImage portable root | AppRoot plus trimmed portable.txt contents, empty if absent | Same | Unqualified |
| Linux AppImage fallback | Directory containing APPIMAGE plus PCSX2 | Directory containing APPIMAGE plus PCSX2x6 | Unqualified |
| -gamecfg | Present; selects game settings file | Not implemented in Qt parser | Unqualified |
| Global INI | DataRoot/inis/PCSX2.ini | Same | Unqualified |

Evidence: standard `pcsx2/Pcsx2Config.cpp:2203–2298`, `pcsx2-qt/QtHost.cpp:2141–2145,2222–2225,2258–2262,1363`, `pcsx2/VMManager.cpp:820–832,1496`; arcade `pcsx2/Pcsx2Config.cpp:2213–2308`, `pcsx2-qt/QtHost.cpp:2089–2090,2169–2172,1317`, `pcsx2/VMManager.cpp:853–862`. Source-level only; native execution remains pending.

Default nonportable paths are Documents/application on Windows, XDG_CONFIG_HOME/application or HOME/.config/application on Linux, and HOME/Library/Application Support/application on macOS. AppImage portable behavior is a fallback branch, not a claim that every AppImage defaults to portable. Do not change portable markers to force redirection.

### Existing manager mismatches
1. `platforms/windows_launch.py:60–150` accounts for the arcade suffix but assumes a flat root for standard PCSX2. This is incompatible with supplied 2.9.129 source. Do not change historical build behavior blindly: introduce explicit, qualified version-specific adapters.
2. `cabinet_preflight.py:50–62` approximates non-AppImage portable paths; its restrictive path containment checks are manager safety policy, not a complete emulator implementation. AppImage needs separate resolution.
3. Both source trees resolve relative DebuggerLayouts and DebuggerSettings against Settings (DataRoot/inis), unlike the current preflight's common data-root base. Absolute folder settings are accepted by LoadPathFromSettings. Evidence: standard Pcsx2Config.cpp:2319–2345; arcade Pcsx2Config.cpp:2329–2355.
4. A game settings override is not a replacement for the base configuration or independent writable data root.

### Arcade manifest and storage source verification
PCSX2x6 VMManager.cpp:1350–1487 resolves subdir from manifest parent (default gameid), ELF and SRAM from that base, and dongle/card from configured MemoryCards. It updates base Slot1/Slot2_Filename and USB1/USB2 Type; configuration transactions must consider emulator-side changes and distinguish temporary overrides from legitimate settings. ACATA.cpp:435–441 explicitly supports absolute mediasrc; relative media resolves from basedir. ACATA_IO_CHD.cpp:17 opens CHD read-only; ACATA_IO.cpp:164–167 can open other images read/write. Only verified read-only media may be shared. common/FileSystem.cpp:848–862 concatenates Path::Combine operands rather than replacing the base with an absolute second operand; do not generalize absolute media support to other manifest fields.

### Persistent write and shutdown evidence
- Both Pcsx2Config.cpp LoadConfig/EnsureFoldersExist enumerate all configured folder roots; creation is not evidence that every folder is written each session. Include inis, per-game settings, input profiles, cards, caches, logs, captures and debugger paths in runtime tracing.
- Standard CDVD/CDVD.cpp:160–162,207–240 derives writable .nvm beside the selected BIOS and saves it; also inspect MEC creation. Sharing one BIOS pathname may share NVRAM even when data roots differ.
- Arcade VMManager.cpp:1674 reads SRAM at startup; 1972 writes it during shutdown alongside NVRAM. DEV9/ACSRAM.cpp:17–39,42–78 uses whole-buffer read/write. Its failed-read branch resets LockSave to false before returning, despite the earlier protection comment. Existing short/unreadable SRAM must be rejected rather than relying on emulator protection. Never run a destructive malformed-save test on real data.
- PINE enable/slot can be reinitialized in VMManager.cpp:3800–3808 (standard), 4048–4056 (arcade). Cold boot is a PiNE.LINK transaction policy, not a claim PINE settings are inherently immutable while running.
- Keep configuration and SRAM modifications outside emulator lifetime. Actual exit and completed writes are required before cleanup.

### Updated CM01 status
Source inspection complete for the supplied PCSX2 2.9.129 command parser (CM01.04). Source-level portable precedence and explicit paths established for both supplied builds; binary correspondence and native traces pending. CM01.05–.08 remain partial until supported-build scope, native behavior and manifest handling are confirmed. CM01.09–.10 remain partial; filesystem tracing and cold-boot lifecycle tests are outstanding. CM01.11 matrix is provisional; other forks/builds must be marked unsupported/unqualified until evidence exists. No runtime changes or emulator execution in this commit.

## Entry-point audit extension

- `tools/windows_cabinets.py:15–63` exposes init (optional copy), register (copy-free), run, recover. Native registration is already a real CLI entry point, not merely an unused helper.
- `platforms/windows_persistent_profiles.py:217–277` runs a QualificationCohort with registered profiles and rejects automatic port changes for registered groups. The existing pending marker is closed only after confirmed cohort disposal. Reuse supervision and ownership concepts, but a pending-run marker alone cannot restore temporary settings.
- `hub/gt3_cli.py:45,161–217` supports explicit executable/ISO/profile paths or generated cabinet group, requires --disposable, and launches via -datapath. Its TemporaryDirectory contains per-node runtime/socket directories, not copies of the emulator. Keep ephemeral IPC isolation.
- `cabinet_gt3.py:143–211` checks generated group schema, fixed profile names, flat INI, explicit BIOS, PINE settings, disabled patches/cheats, ISO hashes and a pending marker. The group lease explicitly guards cooperating PiNE.LINK processes, not independent manually launched emulators. Existing native cabinets need a distinct validator and stronger inactivity checks.
- `pine_go.py`, `pine_link.py`, and `hub/cli.py` did not contain direct copy/provision calls in this targeted scan. A full repository call graph and native filesystem inventory remain open.

### New regression requirements
1. Reject effective data-root mismatches; test both historical flat-root behavior (only for qualified builds) and current appended-root behavior.
2. Resolve debugger folders relative to Settings, not DataRoot.
3. Native portable mode must not combine -datapath with markers; retain the source executable and its own existing data directory.
4. Verify separately resolved NVRAM and SRAM ownership, including aliases.
5. Keep graceful emulator shutdown distinct from forced process disposal. A terminated process is not proof that pending gameplay progress was flushed. Native recovery must not claim preservation after forced termination.
6. Keep per-node temporary IPC directories; remove only unnecessary persistent asset duplication.

## Native Linux binary experiments (2026-11-30)
Extracted original project AppImages, using their unmodified extracted AppRun binaries, an isolated HOME/XDG_CONFIG_HOME/XDG_RUNTIME_DIR, Xvfb/Openbox and private test data. These are not native Windows results. Binary SHA-256 (outer AppImage):
- PCSX2 2.9.129: b7ca976bd5c560151304ec66d602d9ea755fd4b4ef9744d98250f7e74c5b249d
- PCSX2x6 0.2.22: a28e9354046804e9f3d658b63856f7b2d3d53aefd9f141f053ac9926c08c255d

### Configuration initialization
13 of 14 attempted cases completed as expected. Both binaries exited 0 with -testconfig for two separate explicit data paths, default XDG path, -portable overriding -datapath with APPIMAGE environment, native portable.ini, native portable.txt with trimmed relative path. Explicit roots were <argument>/PCSX2 and <argument>/PCSX2x6 respectively. For marker tests APPIMAGE was unset and markers placed beside the extracted executable. The standard -gamecfg argument was accepted with -testconfig; actual game settings application was not tested. Arcade -gamecfg attempt timed out after 15 seconds (source lacks option); leftover process and Xvfb were terminated. Do not classify it as a successful rejection test. No game loaded in these 14 cases.

### Actual game boot, explicit data path
GT3 US 1.10 (serial PBPX-95503, CRC 8AA991B0) and Cobra EX (NM00021, boot ELF CRC FA6CFC70) each executed native ELF, connected to local PINE UNIX socket and exited 0 on repeat run with null audio. Original game ISO and shared absolute CHD used in place. First attempts produced host audio errors; GT3 first shutdown recorded NVRAM saved, Cobra first harness timed out and is not a clean-exit result. Repeat yielded clean exit and socket removal for each. No linked gameplay. Private data only, no production cabinet writes.

### Native portable cold-boot lifecycle smoke tests
Using one unchanged executable per emulator, a private portable.txt root beside the extracted executable (APPIMAGE unset) and the same cabinet files through three phases, with no -datapath supplied. Test harness edited only EnablePINE and PINESlot between complete emulator exits. No manager transaction code involved. Results:

| Game | Standalone before | PINE enabled | Standalone after |
| --- | --- | --- | --- |
| GT3 | ELF executed, correct root, no PINE, exit 0 | ELF executed, correct root, PINE reachable, exit 0 | ELF executed, correct root, no PINE, exit 0 |
| Cobra EX | ELF executed, correct root, no PINE, exit 0 | ELF executed, correct root, PINE reachable, exit 0 | ELF executed, correct root, no PINE, exit 0 |

GT3 first phase used graceful SIGINT fallback; remaining phases used GUI window close. All sockets absent after exit. In each phase the before/after SHA-256 snapshots of cabinet files showed no removals and only INI, playtime.dat and log content changes. GT3 memory cards and BIOS sidecars, Cobra SRAM/dongle/BIOS sidecars, original executable and shared game media retained content; executable and game image hashes were checked before/after the three phases. No gameplay-generated scores or saves were created; this demonstrates cold-boot configuration/persistence of existing files, not multiplayer progress preservation. Hash snapshots do not prove all filesystem write locations; unchanged bytes may still be rewritten.

### Qualification implications
For supplied Linux binaries, actual path selection and original-executable game boot are confirmed. Version-specific native and redirected launch strategies are feasible. CM01.04 complete for pinned source. CM01.05 source and Linux behavior verified for stock 0.2.22 only; derivative forks unqualified. CM01.06–.07 Linux cases confirmed within stated scope, Windows still pending. CM01.08 EX runtime resolution of absolute CHD, private SRAM and dongle verified. CM01.09–.10 partial: observed writes, clean exit and cold-boot toggling, but exhaustive filesystem traces, actual role-field restoration and save-generating linked sessions pending. CM01.11 matrix still provisional by platform. No production code modified.
