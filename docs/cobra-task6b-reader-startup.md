# Task 6B: Windows timing experiment and reader-dependent EX startup

This build retains the opt-in Windows fast-read experiment from Task 6B.
An independent reviewer reports that reader-enabled EX SRAM can lead to the
native CARD R/W LINK ERROR screen and 13-byte idle packets if no reader is
available. The reviewer also reports reproducing a handshake failure by
adding approximately 0.45 ms to each verification check on Linux JP.
These reports have not been independently replicated for this build. In
particular the exact SRAM offset and native branch are not established here.

## Test setup

Use separate disposable profiles, genuine complementary roles and fresh
processes for each test. Do not edit original SRAM files or delete arm markers.

Link-only: use reader-off native settings in the disposable profiles, or
acknowledge the native reader error if the game offers that option. Combined:
keep the reader enabled in each profile; wait for both native reader handshakes.
If the error persists, capture the screens instead of skipping it.

From Command Prompt in the extracted repository:

```cmd
set "PINE_COBRA_TIMING=1" && set "PINE_COBRA_WINDOWS_FAST_READS=1" && call TEST_COBRA_LINK.cmd
```

Fully close both emulators and PiNE.LINK before the combined test:

```cmd
set "PINE_COBRA_TIMING=1" && set "PINE_COBRA_WINDOWS_FAST_READS=1" && call TEST_COBRA_ALL.cmd
```

Collect the entire fresh session directory under
`%LOCALAPPDATA%\PiNE-LINK-Cobra-Direct`. In particular, include `readiness.json`,
`passive-timing.json`, `peer-timing.json`, and the original `relay.jsonl` segments
when present. Capture console and cabinet screens for a pre-relay failure.

## Behavior

A one-time per-cabinet advisory is emitted after at least two seconds of
repeated observed EX length-13 cold-idle samples (mode 2, state 0x201, flags 1)
while blocked on the existing length criterion. It is recorded in
`readiness.json` as `possible_reader_startup_block`, not as a confirmed reader
fault. There are no additional PINE operations and no automatic native UI input,
SRAM edits, initialization exceptions or changes to packet sequence rules.
The 55-byte gate remains until a native-state alternative is independently
qualified. The 8 ms fast-read experiment is unchanged, off by default.

A native latency sweep and precise EX/JP startup trace are independent research
assignments, not a claim of implementation or live qualification in this build.
