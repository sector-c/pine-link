# Cobra gameplay gate audit (2026-11-28)
Static and existing-log review only; no new emulator run, patches, or production registration.

## Original game-layer state
Direct disassembly of recovered original EX and JP CBRLOAD confirms configuration functions EX 0x1D1C30 / JP 0x1D1D70 and state bit helpers EX 0x1D1CB0 / JP 0x1D1DF0. The helper sets or clears bit 0x400 in context word +4 according to its second argument. This is the difference between observed state 0x200 (recent JP title/player selection trials) and 0x600 (historical EX combat). It is not yet proven to be a two-player eligibility predicate; it may be downstream of selection.

Scanning aligned direct JAL encodings in both recovered executables and cross-checking EX with the archived Ghidra instruction-reference TSV yields seven callsites per revision:
| EX | JP |
|---|---|
| 0x13BB38 | 0x13BB38 |
| 0x13C01C | 0x13C01C |
| 0x13CB68 | 0x13CB68 |
| 0x1D5AB4 | 0x1D5BF4 |
| 0x2011B4 | 0x2012F4 |
| 0x201980 | 0x201AC0 |
| 0x201AE0 | 0x201C20 |

EX and JP at 0x13BB38 pass bit 0x4 from game state word 0x59D430 / 0x59D630 respectively. Both 0x2011B4 / 0x2012F4 pass 1 after a branch checking word +4 of a pointed object, and 0x201AE0 / 0x201C20 pass 1. Their meanings and higher-level preconditions are not established. Do not treat these flags as writable fixes.

## Input-control confounder
The historical EX EXP-LINK-004 report explicitly documented a cold restoration before ACJV/GunCon2 setup yielding constant peer controls and zero score, then a later restore after ACJV::START, GunCon2 Set Param and FMV started producing independently changing peer inputs and scores. Exact cause was not isolated. Local JP v10 restored-run logs contain the configuration mapping for GunCon2 but no ACJV::START or FMV started marker; harness reports boot evidence False/True/False on both. Fresh v8 JP log reports True/True/False. Generic GunCon2 text is not evidence of completed device setup. This makes v10 input delivery an uncontrolled variable rather than a demonstrated network regression.

The prior EX EXP-LINK-002 documented service-menu LINK ON 2; recent JP mode3 and receipt checks do not independently demonstrate that UI status or co-op eligibility. EXP-LINK-003 used EX profiles derived from prior service setup, restored role bit after 260 exchanges, and had initial packet counters 1347/1345; JP v8 set role bit before linking and started 1347/1346. No exact historical EX checkpoint archive accessible. No single cause established.

## Discriminating next tests
1. Reproduce EX with full original input-device initialization and historical cabinet/start sequence; verify UI eligibility and actual input.
2. Observe the seven configuration callsites and upstream menu eligibility predicates, without forcing game state. Capture the last eligible/ineligible preconditions before the menu and actual role/peer values.
3. Change one factor at a time, using EX as positive control, then compare JP under matching conditions.
4. Do not resume continuous transport experiments until the original scheduler reference passes actual cooperative gameplay. Preserve all new evidence.
