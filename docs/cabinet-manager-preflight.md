# Cabinet Manager — initial preflight (PH-09 candidate)

This is a standalone read-only Cobra configuration scanner on the current main baseline. It does not start emulators, modify INIs, generate SRAM, or grant writable relay admission. Existing launchers and ownership guards remain unchanged.

## Usage

For two already configured Windows portable PCSX2x6 installations:

    python cabinet_preflight.py --portable "C:/Emulators/Left" "C:/Emulators/Right" --manifest "D:/Arcade/NM00021.acgame"

The scanner reads each effective portable data root's inis/PCSX2.ini. An empty portable marker uses the installation directory. Relative portable.txt data roots within the installation are supported. Explicit paths are also possible:

    python cabinet_preflight.py --cabinet "C:/Profiles/Left/inis/PCSX2.ini" "C:/Profiles/Left" --cabinet "C:/Profiles/Right/inis/PCSX2.ini" "C:/Profiles/Right" --manifest "D:/Arcade/NM00021.acgame"

Offline inspection of copies of Windows INIs from Linux can use --windows-paths and --manifest-path with the actual original Windows manifest location. This is lexical inspection, not a filesystem access check. A single selected manifest is used for both cabinets in this initial checkpoint.

The output is a JSON report of resolved folder and asset paths, PINE settings, shared CHD/ELF indicators and conflicts. Exit 2 indicates conflicts, exit 1 a parsing or input error, and exit 0 no detected lexical conflicts. Even exit 0 is **not** launch authorization. Potential conflicts include configured but disabled card slots and common texture folders; these are conservative warnings, not proof of concurrent writes. Review locally; the JSON may contain private directory names.

## Source basis

PCSX2x6 v0.2.22 VMManager.cpp resolves ELF and SRAM relative to the manifest/subdirectory and dongles/cards against the effective memory card directory. ACATA.cpp SetEnv explicitly accepts absolute media paths; ACATA_IO_CHD.cpp opens CHDs with CHD_OPEN_READ. Pcsx2Config.cpp gives portable markers priority over custom data paths. This does not yet prove concurrent CHD access on Windows.

The real supplied configuration exposed repeated Qt GameList entries. Parsing now selects only the required INI sections, retaining strict duplicate detection there. Actual supplied files were inspected locally and are not committed. A duplicate-configuration simulation with hypothetical separate installation roots detected the shared default SRAM, dongle, memory-card and BIOS directories, and duplicate disabled PINE slot. This is not an inspection of a second actual installation.

## Next implementation gates

1. Add verified native filesystem identities, reparse/hard-link rejection or controlled read-only handling, effective game-specific settings, executable version checks and source asset validation.
2. Implement a no-write preparation preview and a transactional copy-only provisioner for independent persistent state, including private BIOS/NVRAM and dongles, generated manifests pointing at the shared CHD and small private ELF copies. Never silently edit original INIs or the original library.
3. Reconcile the existing offline Cobra SRAM pair utility from research/cobra-continuous-native, with exact revision verification and both emulators confirmed inactive. Never change mounted SRAM. Missing or invalid SRAM requires a qualified native initialization path.
4. Support per-cabinet portable executables and managed ownership; retain the existing explicit data-path launcher. Validate unique PINE slots at runtime. Keep external unowned sessions observation-only.
5. Qualify native Windows simultaneous CHD opens, private writable state, graceful save/exit, repeated launches and actual cooperative gameplay. Adapt the common configuration layer for GT3 and other engines only after defining their requirements.

## Local tests

    python -m unittest discover -s tests -p test_cabinet_preflight.py -v

Ten focused tests passed on Linux, including duplicate Qt list keys, duplicate critical settings, Windows path comparisons and portable markers. No integrated-main suite or native Windows run was performed in this checkpoint.
