# Cabinet Manager: copy-only portable preparation (experimental)

This extends the read-only preflight. The new standalone cabinet_prepare.py
generates two private portable PCSX2x6 program/data copies from explicitly
selected existing portable installations. It is not yet the managed Windows
relay launcher. No changes to the old launchers, protocol engine or ownership
guards. All original INIs, manifests, game assets and emulator installations
remain untouched. The source emulators must be stopped for preparation.

## Usage

Use trusted local files from your own working PCSX2x6 v0.2.22 installations,
a matching Cobra JP or EX manifest, an existing valid SRAM and its original
dongle. The normal path reads the original executable in memory from the local
dongle, checks its exact SHA-256 and verifies the native checksum table. No
extracted CBRLOAD file is required or written. Revision defaults to automatic;
`--revision jp` or `--revision ex` asserts the expected revision. The optional
legacy research override `--cbrload` requires an explicit revision.
Use `--manifest-pcb2` to select a different existing manifest and SRAM for the
second cabinet; this preserves each source's individual calibration.

    python cabinet_prepare.py --emulators "C:/Emulators/Left/pcsx2x6.exe" "C:/Emulators/Right/pcsx2x6.exe" --manifest "D:/Arcade/NM00021.acgame" --revision jp --output "C:/PiNE/pine_cabinets"

This is preview only; it reads and validates source files and prints the
proposed paths and arguments without creating anything. After reviewing and
stopping both emulators, add --prepare --confirm-inactive. The output parent
must exist and be trusted; omit --output to use pine_cabinets beside the
script (independent of the current working directory). The new pine_ output
directory must not already exist.
Use --slots 28011 28012 (default) or two distinct available local ports.
The command does not reserve ports or enforce process inactivity.

The generated layout is pine_cabinets/pine_cabinet_pcb1 and pcb2, each
containing a private portable.ini, inis/PCSX2.ini, copied program executable,
DLLs and selected resource/plugin directories, private BIOS and existing
.nvm/.mec sidecars, private dongle and optional save card, pine_game/boot.elf
and pine_game/pine_sram_pcbN.bin, plus pine_NM00021_pcbN.acgame.
The generated manifests reference the same original CHD, using a relative
path on the same volume and an absolute path on a different drive.
Schema 2 metadata stores cabinet paths relative to the prepared group and
records the CHD SHA-256. The launcher generates private absolute-path
launch manifests after resolving and verifying the media. See
[portable path resolution](cabinet-manager-portability.md).
Neither CHD nor original game library is copied or modified. The original
SRAM is validated with the existing Cobra helper and converted on private
copies to roles 1 and 2. Language, game settings and calibration contained in
that SRAM are preserved; no cooperative-eligibility fields are forced.

The tool refuses hardlinks/reparse points in selected sources, invalid
SRAM/CBRLOAD, non-CHD media, conflicting ports and existing output paths.
Copied files are verified by SHA-256 and source metadata checked before and
after copying. Incomplete output is retained rather than recursively deleted;
pine_session.json is only written after the copy and source checks finish.
This is a trusted offline workflow, not a defense against a racing process
with the same account. Do not share the generated files or the local JSON.

## Limitations

Program copies avoid changing portable markers or original INIs, but are not
yet proven to include every runtime dependency on native Windows. The tool
copies selected graphics/audio/input/UI sections, not all emulator settings,
per-game overrides, extra input profiles, texture packs or unknown plugins.
Window geometry and window-state settings are deliberately omitted to avoid
restoring off-screen windows after moving computers. Recheck native
controls/calibration before play. Default verification checks the original executable in both selected dongles.
The legacy research override verifies a separately supplied ELF instead. Emulator version is operator supplied, not
fingerprinted. CHD header and identity checks are not a full CHD integrity
test or simultaneous-open qualification. No automatic native boot, managed
PINE ownership, port reservation, relay, repeat-session or graceful shutdown
qualification is claimed. Launch arguments are a preview, not authorization.
Do not use this as a production multiplayer installer.

## Verification

18 focused Linux tests passed: the 11 existing preflight tests and seven
new provisioning tests. The positive copy fixture uses synthetic assets and
a synthetic checksum table; wrong CBRLOAD is tested with the real verifier.
Tests check source preservation, separate roles/files, shared media path,
PINE settings, collision, drift, bad assets, hardlinks and failed copies.
No native Windows test, actual game boot or complete integrated regression
was run. The unchanged cobra_sram.py is imported from the existing research
branch (blob 87a2ffd6e7b6a429d48f1757fba8d8be44d65137).

Follow-up: the generated layout now has an experimental owned Windows
qualification adapter. See [portable launch qualification](cabinet-manager-portable-launch.md).
Actual runtime dependencies, effective paths, simultaneous CHD reads,
private writes and gameplay still require native qualification.
