# CM01: Launch-in-place capability audit (initial)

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
- [ ] CM01.04 Inspect upstream PCSX2 source at exact supported revisions.
- [ ] CM01.05 Inspect exact PCSX2x6 and derivative sources.
- [ ] CM01.06 Verify portable marker and command-line precedence against actual builds.
- [ ] CM01.07 Verify version-specific -datapath and -gamecfg.
- [ ] CM01.08 Verify actual .acgame parser and storage resolution.
- [ ] CM01.09 Complete filesystem write inventory with native tracing.
- [ ] CM01.10 Verify cold-boot configuration boundaries experimentally.
- [ ] CM01.11 Finalize capability matrix with version, source revision and test evidence.

No runtime code changed. No live tests performed. Do not merge as completed CM01 or enable in-place writes on the basis of this initial audit.
