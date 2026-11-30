# Cobra EX stock UART bridge: B0 service-test continuation (2026-11-30)

**Status: link accepted; READ/WRITE TEST still fails. PR #39 remains draft.**

These are live results with the user's supplied unmodified PCSX2x6 v0.2.22 Linux AppImage, a disposable Cobra EX (NM00021) profile, and a native process compiled from the original YACardEmu C1231LR reader-state implementation. The reader models were modified only in isolated experiments. No stock emulator code, original game media, or guest instruction was patched.

## What works

- Original stock Cobra EX accepts reader initialization and shows `RPS 30 30 30` with `TEST START`, no `CARD R/W LINK ERROR`.
- The original service test issues `02 07 B0 00 00 00 31 03 85`, receives ACK `06`, and sends enquiry `05`.
- The original LR model replies `02 06 B0 30 30 33 03 86` (command running). Two B0 exchanges occur approximately 200ms apart, then `CARD R/W ERROR`. No game-issued card write/read or saved card resulted.

## Controlled status trials

| Private reader behavior | B0 reply R/P/S | Game result |
| --- | --- | --- |
| Original YACardEmu LR | 30/30/33 | CARD R/W ERROR |
| Complete on first enquiry, move card to head | 31/30/30 | CARD R/W ERROR |
| Idempotent repeat after early completion | 31/30/30 on both B0 exchanges | CARD R/W ERROR |
| Internal card retained, but B0 position reported as 30 | 30/30/30 on both B0 exchanges | CARD R/W ERROR |

None of these synthetic modifications is a qualified real-card-reader behavior or production fix.

## Guest-side RX consumption directly verified

With the **original** LR state machine and an instrumented stock PINE bridge, the IOP RX consumer advanced over all eight status-frame bytes:
- first B0: consumer 148 to 156, **8/8 bytes consumed in 13ms**;
- second B0: consumer 157 to 165, **8/8 bytes consumed in 14ms**.

The B0 ACK byte had also been consumed before each status frame. This proves guest UART byte consumption, not high-level parsing or acceptance.

## Original Cobra EX EE code inspected, read-only

A private 32MiB guest EE RAM snapshot after the error contained service strings near 0x0058E800 and the loaded game's MIPS code. No dump or original executable is distributed.

- `0x002FD758`: service-test call into the `0x002EC730` card routine.
- `0x002EC730`: checks previous R position `0x30` before building the B0 packet, with command mode `0x31` generated at `0x002EC7A8`.
- `0x002EC820`: status handling checks P `0x30`, branches for S `0x30`, `0x35`, `0x32`, and error otherwise; contains a multi-step counter. This is a concrete status-acceptance candidate, but full entry and operation sequencing remain to be mapped.
- `0x002FD0B0` and its error selection branches distinguish card read/write, jam, system and link errors; generic `CARD R/W ERROR` does not uniquely diagnose device state.
- `0x002EA8C0` and `0x002EA8D0`: GP-relative status accessors that can guide read-only observation of the game's own decision.

All offsets are observations in this EX guest only; **do not hardcode them as installation points**.

Secondary observation: some large boot-time `0x7A` font packets were corrupted when sampled from the non-atomic PINE-visible TX ring, leading to model NAK and later retry. Transport fidelity deserves independent hardening.

**Next gate:** inspect the game's live card-test state and P/S status at the failing transition, determine whether the second B0 is a retry or a separate phase, and correct any RX/TX framing races. No generic reader support, card persistence, JP acceptance, or production auto-attach is claimed.
