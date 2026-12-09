# Cobra UE PCB compiled device qualification

2026-12-07. Host-side reference-device integration experiment. This is not a live PS2 guest, a qualified emulator build, or a change to the PiNE.LINK runtime.

## Source and reproducibility

Upstream PR #105 head 743953a3905b4fe482cd62e72bd724015ea28880. Supplied ZIP SHA-256: 1e7e91d718c56546e8a666f41db849ec14b30305cd9419cc4c8bfd9f3dc1c541.

The local reference-v2 patch combines the previous opt-in single-gun USB2 assignment, optional guest compatibility changes and framing candidate with a socket retirement correction. Patched VMManager.cpp SHA-256: 2d4fe1a75e35523277d819fe60a7e15a7b330c4e6948420995f5b06bd705db36. Patched usb-uepcb.cpp SHA-256: 55a3bb88e115613392f331d93e9956203ca054021370ea69c91034e42372d61d.

The separate local build kit cobra-uepcb-build-kit.zip (SHA-256 7e6c96f55eeb6d1c2041ec0fa67d7ef1ede4b02b55e62a88e7e4d2b8329ddc30) contains the patch, source hash manifests, preparation/build/test scripts, C++ harness and captured logs. No proprietary guest material is in it. The kit was prepared and tested from a fresh extraction of the pristine source ZIP.

## Compiled device experiment

Clang 17 compiled five real upstream translation units against the actual source headers: usb-uepcb.cpp, core.cpp, bus.cpp, desc.cpp and deviceproxy.cpp. The test supplies frontend configuration, logging and unused savestate stand-ins; the real device code, USB core, descriptors, packet routing and TCP workers are used. Stand-in USB ports do not emulate the guest OHCI controller. The two test devices use explicit loopback transport and distinct fixed MACs; upstream guest IOP compatibility writes are disabled and iopMem is null.

Two independent processes run the complete 60-1514-byte Ethernet frame length sweep in both directions. Each checks 2,910 frames with byte-identical payload, expected prefix and zero trailer, for 5,820 transfers in the final pair of successful runs. Each checks enumeration, endpoint sizes, distinct MACs, EEPROM words, PHY link status, interrupt/bulk isolation and empty receive queue NAK.

## Shutdown regression

Before the latest correction, host-first destruction completed, but join-first destruction hung after the entire transfer suite and was stopped by a 12-second timeout (exit 124). Closing a descriptor from another thread is not a reliable way to wake a blocked recv. The candidate sets the stop flag, uses socket shutdown to interrupt existing socket operations, joins the worker, and defers listener close until the worker has finished; active peer sockets remain worker-owned.

After the change both host-first and join-first passed in separate bounded processes, including the full bidirectional sweep. This is not exhaustive lifecycle qualification; pending connect/send, contention, reconnect, partial transfers, Windows and other titles remain untested.

## Full emulator build blocker

The complete supplied source is present. Full CMake configuration and a reduced configuration with Qt UI, Vulkan/OpenGL, Wayland/X11, backtrace and optional features disabled both fail at required SDL3 discovery (minimum 3.2.6). The full application also needs the Qt and other development packages specified by the source. The supplied dependency archive and existing AppImage runtime libraries do not supply the complete development SDK. Direct SDK retrieval failed. Stock GSRunner only accepts graphics dumps, not Cobra game boots.

The exact fork provides .github/workflows/scripts/linux/build-dependencies-qt.sh and .github/workflows/linux_build_qt.yml for a network-enabled build host. The separate kit provides a syntax-checked wrapper for that pinned SDK script and a full pcsx2-qt build. The full build has not been completed. No CI workflow was added or triggered.

Next gate: obtain the actual compatible development SDK prefix or a full reference executable/AppImage built with the local reference-v2 patch. Then test original guest USB attachment and INET registration, interface readiness with guest fixes disabled, and real cooperative gameplay. The custom emulator is a reference, not an approved stock-PINE solution.

No VM was run, no upstream repository was modified, and no live-game compatibility or fix for the Windows FMV regression is claimed.
