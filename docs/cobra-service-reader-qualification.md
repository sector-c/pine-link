# Cobra EX Card Reader-Writer service-menu qualification

Tested 2026-11-30 with the user's supplied stock PCSX2x6 v0.2.22 Linux Qt AppImage and genuine EX (CBR2 Ver. B) arcade assets in a private disposable profile. No original game assets, SRAM, dongle or CHD were modified; the CHD was mounted read-only. No emulator or reader binary is distributed here.

## Confirmed service menu

The actual game exposes, at the top level:

    CARD READER-WRITER TEST

Entering opens distinct options:

    CLEANING
    READ/WRITE TEST
    CARD DISPENSER TEST
    PRINT TEST
    CHECK CARD DATA
    TRANSFER CARD DATA
    RESTORE CARD DATA
    RESTORE CARD PRINT
    EXIT

These are original in-game service controls. They are a better qualification target for PiNE.READER than finishing a story, but the transfer/restore operations are potentially destructive. Only use disposable virtual cards.

## Repeatable stock negative control

1. Copy working emulator config and mutable arcade files to a disposable profile. Keep a read-only CHD and independent, writable private SRAM and security-dongle copies.
2. Set the following values in that profile's PCSX2.ini. Keyboard bindings are local test conveniences; do not change the user's normal profile.

    [JVS]
    TestMode = true
    P1_Down = Keyboard/Down
    P1_Button1 = Keyboard/Return

3. Retain these existing settings to capture the UART traffic:

    [Arcade]
    UARTVerbose = true

4. Cold-boot Cobra EX, enter the top-level service menu automatically via the JVS Test Mode DIP switch, then select the fourth top-level item (three Down, Enter). The inner menu initially highlights EXIT; press Down twice (wrapping to CLEANING, then READ/WRITE TEST), then Enter.
5. **Observed actual game result on stock emulator:**

    READ/WRITE TEST
    RPS :  0 ff  0

    CARD R/W LINK ERROR
    PLEASE TURN OFF TEST SW

6. The stock ACUART emulation has no NM00021 reader device. In this run the saved emulator UART log contained 93 outbound bytes, **five valid 0x10 initialization frames** and **six valid 0x80 eject frames**, zero inbound bytes, and no malformed frames. No subsequent genuine RX was observed from the in-game read/write test. The service UI reached a link-error condition, not a reader PASS.
7. Both service navigation and the error screen were captured from the actual running game. Screenshots are retained privately in the testbench, not included in this public repository.

The separate source-level experiment already sent these original game command bytes through the real PCSX2x6 ACUART source and the PiNE socket/PTY bridge to YACardEmu's original C1231BR C++ implementation; ACK and framed initialization/status responses passed in that isolated test. **That is NOT a complete patched PCSX2x6 executable, and cannot be presented as a successful in-game service test.**

## Trace checker

Run from the repository root:

    python -m tools.cobra_service_trace /path/to/PCSX2x6/logs/emulog.txt
    python -m tools.cobra_service_trace /path/to/PCSX2x6/logs/emulog.txt --require-initialization-reply

The strict form returns exit code 2 unless the game-side UART log contains a valid outgoing initialization frame plus an incoming ACK and valid 0x10 response frame. This checks serial protocol progress, **not** menu success or card persistence. A lone ACK cannot qualify an initialized reader.

In the stock negative-control run the strict checker returns 2 and reports:

    tx_packets_by_command = {"0x10": 5, "0x80": 6}
    rx_bytes = 0
    initialization_reply_observed = false

Five checker regressions cover stock TX-only evidence, ACK-only false positives, authentic C1231BR-style status framing, corrupted/truncated replies, and unrelated log messages.

## Remaining release gate

- Compile and cold-boot an actual **patched** PCSX2x6 with the opt-in NM00021 external UART adapter. The supplied build toolchain is still missing SDL3 and other full-emulator development SDKs; the earlier actual UART translation-unit build is insufficient.
- Run YACardEmu as a genuine separate process with isolated cabinet media; verify complete boot-time ACK/status handling before opening the service menu, then enter READ/WRITE TEST. A backend starting is not a reader pass.
- Only once the service menu accepts the reader, run CHECK CARD DATA / READ/WRITE TEST against **throwaway** virtual cards and record the exact card state, wire frames, result screen and file hashes.
- Reinsert a saved card after a cold emulator restart; compare card data before/after to establish persistence, then repeat independently for JP and two cabinets.
- Do not automatically run TRANSFER CARD DATA, RESTORE CARD DATA, card print or dispense on a real user card.

This adds a **verified negative-control test and objective protocol qualification criteria** to PR39. It does not qualify production gameplay or automatic reader attachment.
