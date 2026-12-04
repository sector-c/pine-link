# GT3 stock dual-console baseline on Linux (research only)

This setup reproduces **two original, independently running PCSX2 2.9.129 guests** with independent PINE sockets and the unmodified GT3 USA v1.10 dispatch site. It is a **cold-boot admission test**, **not** proof of i.LINK multiplayer, a linked race, or safe teardown of an installed adapter.

Do not enable the experimental 13-site installer or CORE gate in normal PiNE.LINK startup on the strength of this check. The preflight makes **no guest memory writes**.

## Private prerequisites

- Stock PCSX2 2.9.129 Linux AppImage, an original legally provided PS2 BIOS, and original GT3 USA v1.10 ISO.
- Linux with `Xvfb`, `libarchive` or `7z`, Qt/XCB and required graphics libraries. Software rendering through Mesa llvmpipe was used for the recorded test.
- Python 3.10+ for the preflight; no third-party Python package is required.
- One initialized PCSX2 `PCSX2.ini` to use as a configuration template. Never commit ISO, BIOS, emulator binaries, save files, or private host paths.

The project's private source collection contains `PS2-RevEng.7z.001`/ `.002` and seven `Gran Turismo 3 - A-spec (USA) (v1.10).7z.00N` parts. Assemble **each archive separately** in numbered order before extracting; for example:

```bash
cat PS2-RevEng.7z.001 PS2-RevEng.7z.002 > PS2-RevEng.7z
7z x PS2-RevEng.7z -o./private-ps2-tools

cat "Gran Turismo 3 - A-spec (USA) (v1.10).7z."{001,002,003,004,005,006,007} > private-gt3.7z
7z x private-gt3.7z -o./private-game

./private-ps2-tools/EMUs/pcsx2-v2.9.129-linux-appimage-x64-Qt.AppImage --appimage-extract
```

The AppImage's extracted `squashfs-root/usr/bin/pcsx2-qt` can run directly when FUSE is unavailable.

## Two isolated original emulators

Use different directories for VM0 and VM1, including `HOME`, `XDG_CONFIG_HOME`, `XDG_RUNTIME_DIR`, `XDG_CACHE_HOME` and `XDG_DATA_HOME`. In each profile:

1. Copy an initialized `PCSX2.ini` into `$VM/profile/PCSX2/inis/PCSX2.ini`.
2. Set `SetupWizardIncomplete = false`, `EnablePINE = true`, `EnablePatches = false`, `EnableCheats = false` and `EnableWideScreenPatches = false`.
3. Set `Renderer = 13` to request the software renderer; verify the actual renderer in the emulator's log. Configure `BIOS = <bios-file-name>` and put the private BIOS in `$VM/profile/PCSX2/bios/`.
4. Use **distinct** `PINESlot` values. The recorded pair used 28011 and 28012. Do not assume the socket's exact filename: inspect `$VM/run/` after startup. Here the paths were `pcsx2.sock` and `pcsx2.sock.28012` respectively.
5. Create each runtime directory with restrictive owner permissions (`chmod 700 "$VM/run"`).

Example for each independently provisioned VM:

```bash
Xvfb :171 -screen 0 1280x800x24 -nolisten tcp &
env HOME="$VM0/home" XDG_CONFIG_HOME="$VM0/profile" \
    XDG_RUNTIME_DIR="$VM0/run" XDG_CACHE_HOME="$VM0/cache" \
    XDG_DATA_HOME="$VM0/data" DISPLAY=:171 \
    QT_QPA_PLATFORM=xcb LIBGL_ALWAYS_SOFTWARE=1 \
    "$PCSX2" -batch -fastboot "$PRIVATE_GT3_ISO" &
VM0_PID=$!

Xvfb :172 -screen 0 1280x800x24 -nolisten tcp &
env HOME="$VM1/home" XDG_CONFIG_HOME="$VM1/profile" \
    XDG_RUNTIME_DIR="$VM1/run" XDG_CACHE_HOME="$VM1/cache" \
    XDG_DATA_HOME="$VM1/data" DISPLAY=:172 \
    QT_QPA_PLATFORM=xcb LIBGL_ALWAYS_SOFTWARE=1 \
    "$PCSX2" -batch -fastboot "$PRIVATE_GT3_ISO" &
VM1_PID=$!
```

Confirm that each instance has booted original GT3, and resolve ordinary Qt/audio prompts before admission. The recorded Linux container needed a cubeb/audio error dialog dismissed. The baseline preflight will reject a paused VM.

## Read-only verification

Run the checked-in tool **before any experimental game patch or link-mode installation**, using the exact owned processes and the actual PINE socket names:

```bash
python research/gt3/readonly_dual_boot_preflight.py \
    --peer "$VM0/run/pcsx2.sock:$VM0_PID" \
    --peer "$VM1/run/pcsx2.sock.28012:$VM1_PID" \
    --report gt3-dual-boot-preflight.json

python -m unittest -v tests.test_gt3_readonly_dual_boot_preflight
```

The checker requires Linux `SO_PEERCRED` matching each owned process, original `PBPX-95503 / 8AA991B0 / 1.10` identity and VM running state, unmodified original `0x001152CC` i.LINK JAL and its delay slot, original heap pointer fields, initially idle driver status, and initialized original network-driver pointer. Any mismatch **rejects**; no patch is attempted.

A passing report means **only** `original_dual_boot_verified=true`. It intentionally reports `linked_race_verified=false` and `production_qualified=false`. For post-install and race qualification use separate snapshots and actual game screenshots for **each** console, including results, normal linked-menu return and a finished second race.

## Cleanup, safety and platform scope

Use each unmodified PCSX2 instance's GUI **System > Exit** and confirm its shutdown prompt, then wait for those owned PIDs to exit and stop the two Xvfb servers. This normal GUI shutdown was observed in the uninstrumented stock baseline, but is **not** evidence of safe guest adapter hot-uninstall, normal instrumented shutdown, reset safety or save-state recovery.

Only Linux stock PCSX2 2.9.129 with the original game has been exercised by this new baseline. Windows, PCSX2X6 and production PiNE.LINK startup were not tested here. Keep private game and BIOS assets outside Git and outside evidence ZIPs.

Related validation: [fresh stock dual-boot/PINE report](../../../../reports/gt3-fresh-stock-dual-boot-pine-20261202.md); compare [older linked first-race/re-entry report](../../../../reports/gt3-fileless-completed-race-return-and-second-race-20261202.md) without combining their counters.
