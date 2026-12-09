# Windows native Cobra source configuration relocation

2026-12-06. The user's EX launcher reached the source INI reader but
failed in the strict disposable-profile validator on a folder value.
The traceback does not identify that value. PCSX2x6 v0.2.22
Pcsx2Config.cpp LoadPathFromSettings uses Path::IsAbsolute and
Path::Combine; an explicitly empty setting combines with the base
rather than selecting the absent-setting default. The original source
INI must not be required to satisfy the generated-profile path contract.

The source resolver now reads the original INI without applying the
private-profile validator, locates the exact manifest dongle/card from
its configured MemoryCards folder, and checks both source cabinets
before copying either. In the owned copy, existing in-tree folders
are made relative; external or root-wide folders are mapped into
private directories. External BIOS/support files and immediate
per-game/input-profile INIs are imported; external optional resource
folders, caches and unrelated saves are not imported. Nonlocal
inherited card filenames are cleared and the generated manifest
selects the private dongle and optional card. Copied game INIs have
source folder and card filename overrides removed; unrelated settings
are retained. Strict path checks still apply to generated manifests,
INIs, and launch plans. No changes to original emulator profiles or
game files.

Offline tests: 15 focused methods passed, including four complete
two-cabinet preparation and repeat launch-plan scenarios (relative,
absolute, external, and explicitly blank source folders), source
snapshot checks, flat and nested data roots, BIOS sidecars, private
dongle/card names, per-game override checks and wrong-role rejection.
An additional 48 existing Windows preparation, launch, and
supervision methods ran with 43 passed and five Windows-only skips.
The tested source/preparation modules and new test file match their
committed blobs. The older supplied checkout was used for supporting
tests; the Windows profile/path/launch/cohort modules match the branch
blobs. Full branch regression, native Windows execution and the
user's exact INI contents have not been verified. Runtime handoff,
reader/printer implementation and main are unchanged.
