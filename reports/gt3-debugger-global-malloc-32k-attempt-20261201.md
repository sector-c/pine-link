# GT3 debugger-mediated 32 KiB global-heap allocation attempt (2026-12-01)

## Result: real allocation marker observed, **NOT a clean successful lifecycle test**

This research is an isolated stock-PCXS2 **experimental execution** test, unlike all previous read-only probes. It changed EE **registers in the PCSX2 debugger**, never overwrote CORE instructions or touched the existing relay. The game did not complete the desired enter/exit/reenter sequence and subsequently showed display corruption and TLB faults. Production use is blocked.

### Environment and entry

- Complete unmodified original GT3 USA v1.10 disc (3,878,649,856 bytes), original BIOS, stock PCSX2 v2.9.129, isolated Xvfb display `:113` and XDG profile.
- PCSX2 Debugger enabled through Tools > Show Advanced Settings; execute breakpoint at `0x0026C428` (CORE global `memalign`) triggered while a real game thread was active.
- Paused frame: `PC=0x0026C428`, `RA=0x0014AEB0`, `SP=0x01FCF470`, `GP=0x003579F0`, `a0=0x40`, `a1=0x00060000`.
- Attempted call: set `PC=0x0026C3A8` (GT3's original `malloc`), `a0=0x00008000`, `RA=0x0026C428`; resumed to execute. Paused again at the memalign entry breakpoint.
- The debugger **displayed `v0=0x00A54140` on that stop**. This does **not** match the 32 KiB block's payload pointer below. The stop cannot be conclusively attributed to the immediate return without an instruction trace; a later ordinary memalign invocation could also have hit this breakpoint.
- Restored intended original `RA=0x0014AEB0`, `a0=0x40`, `a1=0x00060000`; disabled breakpoint; resumed.

### Live PINE allocation-chain snapshots

The existing full-chain Read32 probe captured these stages. The relevant header is `0x009C40F0`; requested payload length is 32,768 bytes and would begin at `0x009C4100`.

| Snapshot | Total blocks | Header 0x009C40F0 `next` | `prevFree` / `nextFree` | Errors |
|---|---:|---|---|---|
| Before debugger call | 43 | `0x01F00000` (free arena) | `0x00000000` / `0x0094D640` | none |
| After debugger call | 46 | `0x009CC100` | `0xFFFFFFFF` / `0xFFFFFFFF` | none |
| Title screen after resumed play | 73 | `0x009CC100` | `0xFFFFFFFF` / `0xFFFFFFFF` | none |
| Later game/menu-transition capture | 88 | `0x009CC100` | `0xFFFFFFFF` / `0xFFFFFFFF` | none |

This is an **exact 0x8000-byte allocated payload** with normal `pdistd::Allocator::Rep` markers. It was not present before the debugger call and remained in the address chain after resumption. The transition capture had different global heap counts, but it is **not a proven Arcade menu state**: no 3.5-MiB Arcade backing allocation was confirmed there.

The after-call snapshot also contained a large newly allocated block at `0x00A54130`, corresponding to the debugger-displayed `v0=0x00A54140` in that paused state. This makes return-pointer attribution **ambiguous**. Neither the larger game block nor an existing block may be appropriated as adapter storage. The 32 KiB block is best labeled an **injected-call-correlated reservation candidate**, not yet a proven pointer-retained adapter allocation.

### Failure and interpretation

After resuming with restored visible arguments/return address, the game reached its title menu, but graphics became corrupted (green/missing textures) and later logs reported many TLB misses, including at `PC=0x00262B60`, `0x00263280`, and `0x00260DD0` on addresses near zero. The experiment was stopped without progressing through a verified Arcade exit/reentry cycle.

Likely concerns to isolate:
1. **Breakpoint skip-first behavior:** a breakpoint at the same PC that serves as the injected call's return address may be skipped at immediate return, and the next observed breakpoint could be a later call with different registers.
2. **Caller context restoration:** restoring only RA and formal memalign arguments is insufficient if the debugger-injected detour destroys any live volatile register/condition or leaves the call stack inconsistent. Save all GPRs and PC/SP/HI/LO when testing again.
3. **Executable behavior and game stability** require a clean run without TLB misses before using the allocation in PiNE.LINK.

Next controlled attempt should use a **distinct sentinel return address** with a breakpoint that cannot be confused with the intercepted entry and exact single-step/trace confirmation. After collecting the actual returned `v0` and associated allocation header, restore the full captured register context and resume the original call only once. Repeat with a save state and a clean control run. Do not merge the current prototype or declare the lifetime blocker solved.

Original `main`, adapter and PFIM/PFIS/PFWE relay are unchanged.
