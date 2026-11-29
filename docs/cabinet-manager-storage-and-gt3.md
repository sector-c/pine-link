# Cabinet Manager: optional media layouts and GT3 integration

These are experimental development features. Offline tests use synthetic assets; neither native Windows gameplay nor GT3 live bus/guest behavior is qualified by these changes. All paths refer to user-owned local files. Never distribute generated game images, BIOS, SRAM, or memory cards.

## Cobra on Windows

The original schema-2 shared external CHD mode remains the default. New preparation options:

- `--media PCB1_CHD PCB2_CHD`: explicitly select two compatible CHD files; the files can be identical copies at separate paths. Both full SHA-256 hashes must match. The original common Cobra manifest is still the source for the other assets.
- `--embed-media`: copy an independent CHD into each private cabinet (`pine_game/pine_media.chd`). Can be combined with explicit source media paths. The default does not copy media.
- `--copy-extra-tuning`: additionally copy selected CPU, recompiler, speedhack, gamefix and SPU2/Mixing sections; these settings are experimental and do not constitute a game-compatibility recommendation.

Example (add the normal `--emulators`, `--manifest`, `--cbrload` (legacy research only), `--revision` arguments):

    python cabinet_prepare.py ... --media D:/Games/PCB1.chd E:/Games/PCB2.chd --prepare --confirm-inactive
    python cabinet_prepare.py ... --embed-media --prepare --confirm-inactive

Schema 3 records a separate storage locator and digest for each cabinet when two distinct external CHDs or embedded CHDs are selected. Embedded paths are constrained to their own cabinet. External media remain outside the group. Unexpected embedded CHDs are rejected during migration. Schema 1/2 existing launch compatibility is retained; schema 1 is not automatically migrated.

Launch as usual. If two external CHDs relocate independently, supply `--media NEW_PCB1_CHD --media-pcb2 NEW_PCB2_CHD` to `cabinet_launch.py` or `cabinet_migrate.py`. A single `--media` still selects the same compatible external file for both. Omit media overrides for embedded groups; the migration tool copies the private media with the rest of the cabinet and validates the persisted paths. Keep the original source offline and intact. Native private destination ownership and pending-run checks still apply.

## Settings portability

Preparation includes a per-cabinet `settings_inventory` in the generated metadata and preview report. It identifies source configuration keys present or absent in the generated INI, without exposing values. A present key may have been deliberately rewritten by the manager. The inventory identifies common local asset folders not imported, including per-game settings, input profiles, textures, plugins, patches, cheats and shaders. Non-default external asset paths and unknown plugin directories are not discovered or imported. This is a bounded inventory, not a full PCSX2 compatibility scan.

The existing allowlist remains the default. Additional tuning sections are copied only with `--copy-extra-tuning`; path-valued keys identified by the existing suffix filter are still omitted. The manager retains ownership of PINE, BIOS, memory-card, pause and other managed values. Per-game overrides, extra plugins, texture packs and custom asset relocation are still unqualified and are not silently enabled. Existing Cobra migration copies its known, already-provisioned private settings; it does not authorize newly added per-game overrides.

## GT3 on Linux

`cabinet_gt3.py` creates a new, relocatable *disposable* group from 2–8 explicitly stopped, independent PCSX2 profile templates with local default BIOS and memory-card folders. It copies private BIOS/NVRAM and memory-card trees, a selected INI, and optionally an ISO per profile. It never edits templates. The executable remains external and is recorded relative to the group where possible. One shared ISO or one byte-identical ISO per cabinet is supported. Use `--embed-media` to copy each ISO privately. Moving the group and external executable/library together with the same relative layout preserves paths. Moving external files independently requires a new prepared group or the existing explicit-path launchers; no automatic search or path rebinding for GT3 is implemented yet.

    python cabinet_gt3.py --output ./pine_gt3 --pcsx2 ./emulators/pcsx2.AppImage --iso ./games/GT3-USA-1.10.iso --profiles ./profile1 ./profile2 --confirm-inactive-disposable
    python pine_link.py --gt3-managed --cabinet-group ./pine_gt3 --disposable
    python pine_link.py --gt3-hub --cabinet-group ./pine_gt3 --disposable

The existing `--pcsx2`, `--iso`, `--profiles` launch route remains available, mutually exclusive with `--cabinet-group`. The new route resolves group paths, verifies compatible media SHA-256, private root permissions, profile isolation and selected managed settings, and acquires an exclusive cooperative group lock. A pending marker is retained if successful cleanup is not confirmed by the launcher. Never clear this marker simply to launch. This is not a sandbox against other processes under the same account; do not manually run these profiles while the group is in use. The disposable confirmation is still mandatory, and valuable saves must remain in the original templates.

No changes are made to GT3 guest installation, relay, admission, staging, role negotiation, or bus/session management. The existing native game identity and lifecycle gates continue to control admission. Matching media hashes only establishes identical copies, not that an arbitrary ISO is the supported revision. Native testing of exact PCSX2 paths/settings and live initial entry, Compete/Broadcast, topology transitions, shutdown/restart and persistence remains required. Windows GT3 launch and cross-account GT3 migration are not provided.
