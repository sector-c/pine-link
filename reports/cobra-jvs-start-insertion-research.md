# Cobra: JVS P1 Start to trigger physical card insertion (research)

> **Superseded implementation:** JVS Start-triggered insertion was removed after a failed live user test. This report is retained as historical input-mapping research, not current usage instructions. Native on-screen insertion remains under investigation.

Status: **JVS signal identified, edge gate tested, guest PINE observation unresolved.**
This report does NOT qualify Start-triggered insertion in a live game. The working
saved-card automatic reinsertion has not been disabled.

## Input source, not an emulator keyboard shortcut

The stock PCSX2x6 source defines `ACJV::JVS_BTN_START = 0x0080` in
`pcsx2/DEV9/ACJV.h`. `ACJV_Inputs.h` binds `P1_Start` to that
JVS switch, independently of the host keyboard binding. The Cobra NM00021 gun
mapping in `pcsx2/DEV9/ACJV.cpp` uses a **different** pedal switch
(`JVS_BTN_3 = 0x8000`) and gun trigger switch
(`JVS_BTN_LEFT = 0x0008`). The original JVS
`READ_INP_SWITCH` handler returns the P1 switch word by evaluating
`m_jvsButtonState[0] | m_jvsMacroButtonState[0]` and writing the
low/high bytes to its reply. Only the **P1 JVS Start** bit 0x0080 should
trigger physical insertion. Do not use SDL keyboard Return, DS2 Start,
gun trigger, pedal, P2 Start, or a general-purpose controller hotkey.

Source:
- https://github.com/PS2Homebrew-arcade/pcsx2x6/blob/master/pcsx2/DEV9/ACJV.h
- https://github.com/PS2Homebrew-arcade/pcsx2x6/blob/master/pcsx2/DEV9/ACJV.cpp
- https://github.com/PS2Homebrew-arcade/pcsx2x6/blob/master/pcsx2/DEV9/ACJV_Inputs.h

## Why the direct PINE read is not sufficient

The PCSX2x6 JVS response buffer is exposed inside the device at
`ACJV_RDBASE = 0x12404000`. However PINE's `MsgRead16` implementation
uses **EE-side** `memRead16(address)`, not a device-specific JVS RPC.
In a disposable emulator experiment, EE PINE reads across
`0x12404050..0x1240421E` yielded zero with guest TLB misses for the
`0x124040xx` region. They did not observe a usable Start transition.
The diagnostic emulator subsequently encountered an independent SIGSEGV in
`ACATA_IO.cpp::IO_Read/FSeek64` while loading arcade CHD data, so this run
could not identify a stable post-boot P1 switch mirror.

Do not wire the gate to `0x12404000`, infer a Start event from a keyboard
binding, patch the emulator, or disable PINE's existing reset/cursor checks.

## Prepared gate

`research/loco/jvs_start_edge.py` provides `JvsP1StartGate`:
- Requires an explicitly **verified guest JVS P1 switch word**;
- Requires the original Cobra `0x33` to have already delivered
  WAITING_FOR_CARD (`R/P/S 30 30 34`) to the game;
- Requires Start to have been released while waiting before a new P1 Start
  rising edge (`switches & 0x0080`) can fire;
- Fires at most once per read cycle; resets when read waiting/guest
  authorization ends;
- Rejects malformed input and ignores unrelated JVS bits.

Unit tests cover pedal/trigger exclusion, Start held before waiting,
session reset, one event per read cycle and invalid data. The helper is
not attached to a runtime polling source yet, so **no active gameplay
behavior has changed** in this commit.

## Required integration test

1. Identify a **guest-visible, read-only** EE/IOP mirror of the original JVS
   `READ_INP_SWITCH` P1 word for the exact Cobra EX and JP revisions.
2. Calibrate PINE snapshots with hardware P1 Start released/pressed/released;
   separately press pedal, gun trigger, P2 Start and PS2 pad Start as negative
   controls. Verify a stable P1 bit `0x0080` edge across resets.
3. Sample that mirror through the **already-leased** hub PINE connection;
   never open a competing PINE client. Guard the address with game/code
   fingerprints, VM generation and guest read status.
4. Link the verified bit edge to an insertion request **only after** the
   original `0x33` has reached WAITING and only when the selected card is
   valid/unlocked. Keep manual and blank insertion options unchanged.
5. Cold-boot stock PCSX2x6 and prove no insertion at boot, no insertion on
   gun/pedal, no insertion when Start is held before waiting, one insertion
   on newly pressing JVS P1 Start while WAITING, and a second successful
   read/eject/reinsert cycle. Check both EX and JP and Windows.

Until the PINE input source is verified in the running game, retain the
already-proven automatic selected-card reinsertion instead of regressing
normal gameplay.
