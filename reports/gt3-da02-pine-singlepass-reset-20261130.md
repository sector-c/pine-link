# GT3 DA02: PINE payload + one guarded CPU-thread commit through F8 reset

**2026-11-30. Live stock PCSX2 2.9.129 Linux**, original GT3 USA v1.10, independent scratch-profile emulator, disposable/owned research-only test, no Cabinet Manager launch. **No production direct installer enabled.**

## Why this experiment matters

A successful preceding run transferred the full 2,736-byte generation-bound PFWE STATUS-ACK executable payload over PINE while the game was paused, then used two separate guarded native F9 passes (11 native heap fields and 14 original code hooks). But after the same-process F8 reset, the second generation's **five allocator free-list fields changed between the heap pass and hook pass**. The original-hook admission guard rejected activation without installing any hooks. One pointer at `0x004A9ECC` changed from expected `0x00996F00` to `0x00B04440`; other changed fields were `0x00996F04`, `0x00996F08`, `0x0098EEC8` and `0x00996F0C`. These changes are consistent with continued game allocator activity, although its exact responsible thread/function was not proven. **Static heap readback across separate F9 phases is not a safe activation lease.**

## Single-pass alternative, actually executed

The existing original-GT3 preflight and compiled PFWE/STATUS-ACK guest were unchanged. For each generation:

1. On an explicitly disposable original GT3 VM, normal UI pause was observed. PINE transferred and read back the **complete 2,736-byte executable image** in bounded 512-byte chunks into originally zeroed candidate memory. Before activation, native heap fields and all 14 original hook words still matched the unmodified game.
2. The VM resumed. A single native PCSX2 F9 Reload Patches invocation used **176 halfword preconditions** covering original hook words, original heap metadata, original GT3 instructions/prelink anchors and sampled PINE guest code. One **25-write command group** applied the **11 native heap metadata edits and all 14 original integration hooks** in the same EE CPU-thread VSync patch pass, with the last hook as the single-use guard sentinel. Its complete initial readback matched, and the patch file was removed/disabled through F9.
3. The post-activation guard checked **all 14 hook words, the full 2,736-byte code image and both allocated header-Rep FLAG markers**. It did **not** demand that every free-list pointer remain unchanged *after* gameplay resumed; free-list links can evolve legitimately. This is still no IOP exclusion, atomic heap reservation, or authenticated runtime reset epoch.
4. Real GT3 **Arcade > i.LINK Battle** invoked the existing guest worker and transferred original PFWE callback ownership; a native STATUS event returned **ACK ID 1**, matching experimental generation, fault 0, event state 0, and the independently sampled **76-byte original GT3 status block matched the callback payload exactly**.

A stand-alone single-generation one-pass run passed all these gates (worker thread 21, heartbeat **27→105**, generation **443843926**) and its PINE client disconnected/reconnected without ending the VM. All controlled test processes exited 0.

## Two generations, same stock PCSX2 PID and socket

The final full reset/recovery trial successfully repeated the one-pass PINE payload method twice:

| Evidence | Cycle 1 | Cycle 2 |
|---|---|---|
| PINE image | 2,736 bytes at `0x00AFC440` | 2,736 bytes at `0x0098EF00` |
| Guest generation | **760191885** | **2755352684** |
| Native heap/hook activation | One guarded F9 pass, 11+14 edits | One guarded F9 pass, 11+14 edits |
| PFWE registered handler | `0x00AFC790` | `0x0098F250` |
| Guest handoff/ready/thread | 1 / 1 / 21 | 1 / 1 / 21 |
| Native STATUS event | **ACK ID 1**, exact native effects | **ACK ID 1**, exact native effects |

Following cycle 1, native F8 reset **erased the old guest image and generation** while leaving **PCSX2 PID 25939 and PINE socket inode 1323027** unchanged. The old IPC connection was discarded. A new PINE client verified the **original initialized GT3 prelink state and exact executable anchors** before preparing a different native arena and generation. Its staged code, all hooks, and allocated-Rep markers were verified after one-pass activation.

The second worker rejected a separately injected STATUS event using the **obsolete generation 760191885**, reporting guest fault **4**, leaving the last acknowledged ID **1**, and leaving the exact native status bytes unchanged. The final PINE client disconnected **while stock PCSX2 was still alive**. The separate owning disposable harness then shut down emulator, hub and Xvfb: **exit 0/0/0**; cgroup **OOM and OOM-kill remained 0**. The native emulator log contained **no reported EE TLB misses** in this successful run. The test wrote its verified success marker.

This demonstrates **explicit controlled reset/restage without emulator relaunch**, not automatic same-generation recovery, savestate rewind detection or general exactly-once delivery. The intentionally invalid old-generation callback tested rejection, not a valid multi-VM multiplayer exchange. **Only one physical GT3 emulator** was used.

## Failed paths and admission lessons

- A first reset/reconnect harness attempt asked for a new PINE connection snapshot **before opening the socket** and failed. Calling the PINE read-first handshake fixed that test error.
- The **two-pass heap-then-hook** reset trial rejected second-phase activation on changing free-list fields; its guard blocked writes. This is the important live counterexample that drove the one-pass design.
- The first one-pass reset trial wrote the combined 25 words, but the harness incorrectly required **every free-list field to remain frozen after the VM resumed**. Correct qualification retained immutable **allocated Rep markers, complete code and 14 hooks**, while allowing legitimate free-list link changes.
- All failures occurred in independently owned disposable test processes that were disposed by the test harness. They are not proof of safe rollback for arbitrary non-owned emulators.

## Reproduction and exact evidence

- `gt3_da02_pine_singlepass_reset_recovery_20261130.zip`, SHA-256 **`c90b22444b9b6b8e11cb3025d523ebad3516483e82085b12653e7649f2efcbeb`**, includes the exact one-pass and reset harnesses plus successful/failed stdout and stock emulator logs; **no game, BIOS or emulator binaries**.
- Successful two-generation script SHA-256: `e6c5a1e5591b3d58fe8adfba53af8198f569bbddb1f441d24706764b574757c8`.
- Successful live log SHA-256: `f649372ea5e87be07d5462f725259bac57866754995ff749b2f27f4d8023b28a`.
- Stock PCSX2 native log SHA-256: `a93c72b8a9dce5c00f45f5b5881cdb7de2093bef8afacbd89e956b67919e7ef4`.
- Independent single-pass run log SHA-256: `2749be1aa8fc112c7d95551be7075b0b7bb4a9cc268471c3c4909dc9d09f2b77`.
- Two-phase allocator mutation diagnostic log SHA-256: `ca44c2fcaf4c09a001f83207e438997c630b56ccc229e33adc58b22465c561f2`.

The harness is bounded, scratch-profile and **research-only**; it reuses the previously verified native adapter, managed read-only preflight and previous STATUS-ACK/replay semantics. The inherited reference log label `STOCK PNACH-ONLY...` does **not** describe code staging: the exact scripts and PINE staging log lines show the payload was transferred by PINE, while the single F9 pass contained **only the 25 native metadata/hook words**. No default code or PFWE behavior was changed. Unchanged offline regressions were intentionally not repeated.

## Decision

**Qualified narrowly:** stock PCSX2 accepts a full PINE-supplied guest code image; a single supported EE CPU-thread VSync activation pass can then hand off original PFWE and process valid ACKs; explicit same-process F8 reset followed by fresh PINE connection, new code, new generation and stale-event rejection works in a controlled single-VM experiment.

**Still blocked for production:** PINE's pause/status lacks a continuous exclusive CPU/IOP boundary; native heap edits remain host-generated, not a guest allocator transaction; the 25-word F9 sequence is EE CPU-thread serialized but **not atomic across IOP activity or resets**; unowned partial-install cleanup, authenticated reset/savestate epoch, full pending RPC reconciliation and real two independently launched GT3 VMs are unqualified. Do **not** automatically install into user-owned PCSX2, require a custom emulator, remove the draft status of PR #38 or claim full independent attachment.

**Next development priority:** a small **guest-owned heap reservation and one-shot commit/abort bootstrap** that consumes PINE-staged code/data and a fresh session generation, exposes a bounded quiescence/retirement acknowledgement and minimizes the F9 mechanism to a temporary supported activation trigger. Preserve the existing PFWE/ACK/replay implementation.
