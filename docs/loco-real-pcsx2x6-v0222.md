# PiNE.LoCo real-PCXS2x6 source and stock runtime qualification

Date: 2026-11-30. Local-only, offline experiment. No game, BIOS or dongle bytes are included here.

## Test provenance
- Supplied archive CTA-Decomp.7z.001–.007; extracted PCSX2x6 v0.2.22
  Linux Qt AppImage and matching packaged 0.2.22 source tarball. No GitHub
  repository download or other emulator substitute was used for the run.
- Emulator source: original ACUART_GLUE.cpp SHA256
  e446c58cfb8807d534cfae71fd033193b5960a7c82f727264e3520ddc98f5b11.
- Original ACUART.cpp SHA256
  882b7523cb1fe19fb2b1026dd9f25b1f4f6b2c7c003184ecfbfc90413ec04bd5.
- Unique per-revision disposable HOME/config/data/cache/run, independent
  emulator memcard dongles and mutable SRAM, shared read-only CHD.
  No patches or cheats, reader disabled on the stock runtime.
- CPU/memory: constrained Linux host, approx 1.5 GiB RSS observed per
  running emulator. Two simultaneous game instances were not run.

## Genuine game-side runtime results (unmodified AppImage)
- EX: native arcade configuration loaded, CHD opened, BIOS selected explicitly,
  ELF launched and native UART transmit messages logged.
- JP: separate configuration, dongle and SRAM; likewise ELF launched and
  native UART transmit messages logged.
- Each saved log contains FIVE valid repeat command packets:
  02 07 10 00 00 00 31 03 25.
- No ACUART:RX messages in either saved stock log. This is expected because
  this stock emulator has no NM00021 ACUART device registered.
- Actual program reached its UART driver. Gameplay, card reader acknowledgements,
  card read/write, menu interaction and image screenshots were not tested.
  These logs cannot establish that the emulator accepted a peripheral.

## Actual modified PCSX2x6 source compilation
- Used included patch helper to add original LoCo ACUARTDevice to a
  disposable 0.2.22 checkout; backup of original ACUART_GLUE.cpp retained.
- g++ -std=c++20 -O1 -msse4.1 compiled the actual modified
  ACUART_GLUE.cpp and unchanged ACUART.cpp into separate objects with
  real PCSX2x6 source headers (no fake UART implementation).
- Linked these production translation units into an isolated integration
  executable with only non-UART host services mocked (Config, logger, interrupt
  sink). Tests passed:
    - RRV NM00001 status C01 remains intact.
    - BG3 NM00010 init reply intact.
    - NM00021 with no endpoint fails closed and removes stale prior device.
    - Explicit NM00021 endpoint attaches the external UART device.
    - Immediate guest TX reaches a local AF_UNIX peer, matching Cobra init.
    - Peer ACK travels back through the actual UART RBR/LSR MMIO API.
    - UART Tick raises an interrupt, RX FIFO drains, reset/close succeeds.
- Repro command, after patching a disposable source tree:
  python tools/loco_real_source_test.py /path/to/pcsx2x6-0.2.22

## Full executable build blocker
A real PCSX2x6 CMake configure was attempted with the packaged source,
non-Qt mode and optional renderer features disabled. CMake stopped at
find_package(SDL3 3.2.6 REQUIRED), because the SDL3 development SDK is not
installed and not supplied by the dependency bundle. The extracted AppImage
has a runtime libSDL3.so but not SDL3 headers/CMake metadata. This *cannot*
be treated as a successful patched emulator build. Other development dependencies
(Qt6 6.10.1, KDDockWidgets, plutovg, ryml, etc.) may also be absent.

YACardEmu-CI source has empty third-party submodule directories; the
provided YACardEmu-Release.zip contains a Windows executable, not a
Linux executable. Thus no real YACardEmu reply was tested.

## Next qualification gates
1. Install actual SDL3/Qt6/KDDockWidgets and related development SDKs in a
   disposable Linux toolchain, or use a prebuilt **patched** PCSX2x6 build.
2. Start the GPL YACardEmu process on an isolated PTY/Windows named pipe.
3. Run genuine Cobra EX and JP cold boots using the patched PCSX2x6 and
   capture both TX and RX; identify the model, handshake status and timing.
4. Persist new card writes and verify reload after a cold restart; separately
   qualify Pair Play independent player media and Windows native behavior.
5. Keep PR39 draft pending genuine emulator+reader response verification.
