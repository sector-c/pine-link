# TC4 RAM-only installation at debugger entry (research)

## Result

2026-12-05 project-local date. Two fresh local disposable PCSX2x6 v0.2.22 Linux processes, original System 256 BIOS, NM00032 media, complementary JVS cabinet settings, private Unix endpoints. Both manifests load the original, hash-verified TC4LOAD directly; no generated ELF copy, emulator change, or boot-stage patch. Launching with `-debugger` stopped both at original EE entry PC `0x00100008`, independently observed in both debugger windows. The original entire RPC replacement window matched the local ELF, the three context service/semaphore/size words and mailboxes were zero, and the native link object and flags were zero. PINE reported paused status 1. A 360-byte existing handoff shim was installed into EE RAM only and read back before either VM resumed. The same pinned PINE sockets were transferred to the live provider. Both original executables retained SHA-256 `eae3aed7d74462857b7fe0338beed93979a47aa6d5f4dafa4f9c4ef4096d415c` after the trial.

The 65-second run observed both cabinets at link state 3 from 20.065 s onward (45 consecutive one-second observations); final link states 3/3, original native frame counters 1093/1136. Sends 1994/1964 (3958 total), receives 1964/1993 (3957 total), one pre-open drop, zero sampled native transport errors. Native socket open and HELLO/ACK traffic observed. No combat, cooperative menu selection, or independent final buffer inventory performed in this run. Prior cooperative startup used the staged route; equivalence beyond transport is not yet qualified. Both disposable processes terminated after the run.

## Reproduce

Apply cumulative patch or incremental after cooperative-start research. Use the exact original TC4LOAD and a clang with MIPS support. Use fresh disposable profiles, private directories mode 0700, distinct Unix PINE endpoints, separate dongles/SRAM, `platform=super256`, original System 256 BIOS, normal complementary roles. Launch original manifests with PCSX2x6 `-debugger` (not `-nogui`). Independently check that the actual EE PC arrow is at `0x00100008` in BOTH debugger windows. Do not use an arbitrary paused VM. Do not resume until the installer confirms both writes and readbacks.

```
python -m research.tc4.fileless_entry /path/to/original/TC4LOAD \
  /private/a/pcsx2.sock.28151 /private/b/pcsx2.sock.28152 \
  --pids PID_A PID_B --confirm-disposable --confirm-both-debugger-entry --seconds 65
```

On `Both installs verified`, resume both debugger windows promptly. The CLI never auto-resumes; its bounded resume window is 30 s. Stop on any uncertainty, terminate both VMs, never restart or attach a second provider to the same VM. No rollback/replay of uncertain writes. Verify role order master then slave. This test uses normal emulator debugger controls for pause/resume; all guest writes occur through PINE. The compiler generates a temporary shim object, not a replacement game ELF.

## Safety and remaining gates

The user/operator's debugger observation is an essential external precondition: stock PINE does not report EE PC, certify a debugger execution barrier, or authenticate VM reset epochs. Paused status and zero contexts alone do not prove no thread is executing the target. The test demonstrated the emulator's entry-break behavior and successful execution of the RAM patch with its current recompiler; it does not establish general PINE JIT invalidation or safe arbitrary hot attach. Do not automate admission using only the read-only checks. Process checks are not proof of ownership of a manually supplied PID; this remains explicit disposable research. Do not enable in the ordinary hub or Start.cmd. Guest RPC substitution still models interface/address responses rather than real IOP completion. No native list, semaphore, or transport flag writes by the host. Normal startup without debugger, Windows, reset/disconnect recovery, repeated sessions, and combat remain open. No production file changed; current-main full regressions not run. Nine new offline installation tests, 72 total focused tests, using exact PINE client and TC4 decoder plus older platform dependencies. Existing summary scope label in live evidence was inherited from staged runner; new source emits correct debugger-entry label.
