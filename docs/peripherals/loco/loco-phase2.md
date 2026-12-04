# PiNE.LoCo Phase 2: Local UART transport prototype

Status: staged prototype. Linux local transport and a C++ emulator shim have passed synthetic tests. Neither a complete PCSX2x6 build nor an actual Cobra/YACardEmu game exchange has been verified.

The maintained PCSX2x6 defines an ACUARTDevice extension with TxByte, RxByte, HasData, Tick and Reset methods. Existing SetupGameHandler registrations include NM00001, NM00010 and NM00015, but not Cobra NM00021. The experimental adapter in emulator/ACUART_LOCO.h implements this interface, enabled only when the game ID is NM00021 and the process environment variable PINE_LOCO_COBRA_ENDPOINT is set. It does not alter game binaries, PINE ports, dongles or LINK relay behavior.

Linux usage: run python -m loco.pty_bridge --socket /tmp/cobra-player1.sock. The program prints a PTY such as /dev/pts/5. Configure the standalone GPL YACardEmu process to use that PTY serialpath and launch an experimental emulator build with PINE_LOCO_COBRA_ENDPOINT=/tmp/cobra-player1.sock. Each cabinet must use a different socket, PTY and card directory. The Linux bridge is byte-transparent and owner-local; it does not emulate the reader commands.

Windows concept: configure YACardEmu-imas as a named-pipe server and set the emulator endpoint to its matching Windows named-pipe name. Windows native behavior has not yet been compiled or tested; its overlapped I/O and cancellation still require review.

The patch helper emulator/patch_pcsx2x6_loco.py checks original source structure, defaults to read-only, and requires --apply --confirm-disposable-copy to modify only a disposable PCSX2x6 clone while making a backup. The C++ shim is separately MIT licensed, with no YACardEmu GPL source copied. The device preserves immediate guest TX briefly (at most 500 ms before initial connection) to prevent an observed lost-cold-boot-init race, and discards stale pending TX if the reader stays absent.

Synthetic evidence: the Phase 1 tests, five PTY bridge tests, two patch tests and native C++ to PTY roundtrip test total 16 passing local tests. Additionally a compiled standalone C++ shim confirmed receive interrupts and reset. These tests use fake readers or stubs, not PCSX2x6 gameplay.

Next gates: build a disposable maintained PCSX2x6 with shim; run isolated YACardEmu over PTY/pipe; capture genuine Cobra EX/JP UART ACK, ENQ, card status and read/write; verify card issuance and cold-boot persistence; qualify Windows and multi-cabinet operations. Do not present a CARD-ready GUI indicator on socket/process presence alone.

References: https://github.com/PS2Homebrew-arcade/pcsx2x6/blob/master/pcsx2/DEV9/ACUART_GLUE.h and https://github.com/PeanutNeko/YACardEmu-imas .
