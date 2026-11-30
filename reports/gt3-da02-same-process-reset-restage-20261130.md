# GT3 DA02: stock PCSX2 same-process reset, native restaging and old-generation rejection

**Date:** 2026-11-30
**Environment:** Original GT3 USA v1.10, unmodified stock Linux PCSX2 2.9.129, one independently launched disposable scratch VM, software renderer, native F8/F9 hotkeys, PINE Unix socket. No Cabinet Manager.
**Outcome:** TWO guest generations with native adapter execution and PFWE ACK inside ONE PCSX2 process and socket, then old-generation callback rejected. This is a controlled experimental qualification only, not production non-owning recovery.

## Exact live sequence

1. On a fresh paused native prelink GT3, read-only preflight selected native heap base **0x00AFC440** and generated a 2,736-byte unchanged experimental PFWE/STATUS-ACK adapter. First build generation: **4230482382**. The local harness deliberately disabled PINE guest-write methods for installation. The stock PCSX2 per-game F9 patch loader applied 695 metadata/code words, then 14 original EE hooks in a separate phase. Each .pnach file was removed and disabled after exact readback. Original native i.LINK Battle reached handler 0x00AFC790, handoff=1, ready=1, thread=21, and advancing heartbeat. One test-only PFWE STATUS callback was published through PINE **after** installation and produced native ACK ID=1, correct first generation, fault=0, exact 76-byte game status effect.
2. The harness sent the stock **F8 VM reset hotkey**. The first adapter code and allocation-generation marker disappeared. The PCSX2 **PID 19280** and PINE **socket inode 1317528** remained unchanged. The old PINE connection was closed, and a new PINE client connected to the still-running emulator. An early preparatory trial showed checking ELF signatures alone was premature because GT3 native i.LINK had not reinitialized; the successful run explicitly waited for the complete fresh prelink watch tuple **(0, 9753904, 0, 0, 0)** before initiating read-only native heap preflight.
3. A new valid paused preflight selected a **different native heap base, 0x0098EF00**, and a new adapter build generation **929183406**, not the old base/generation. Two fresh F9 patch-loader phases again applied 695 metadata/code words and 14 original integration hooks, then were disabled after exact verification. **No PINE guest writes occurred during either installation.** This validates that a persistent emulator PID/socket does not imply persistence of the original heap address or guest adapter.
4. With both new patches disabled, normal GT3 Arcade > i.LINK Battle entered the new worker. The native PFWE registered handler was **0x0098F0D0**, with handoff=1, ready=1, worker thread=21, new generation=929183406, fault=0 and advancing heartbeat. One new-generation test-only PINE-published STATUS callback was acknowledged with **returned ID 1**, correct new generation and no fault, and the game's real native 76-byte status block matched the callback payload.
5. The harness then deliberately published a **different STATUS payload with sequence 2 but the old build generation 4230482382**. The fresh guest reported **fault=4**, did not advance the acknowledged ID beyond **1**, left the callback mailbox occupied, and **did not change the previously verified native status block**. No retry or restoration was attempted after the expected fault.
6. At the end PCSX2 still had **the same PID and socket inode across both guest lifecycles** and remained running after all PINE clients were closed. Only then did the separate disposable research harness clean up its owned emulator, hub and Xvfb. All three process exits were **0**, with cgroup OOM and OOM-kill counters both zero. The live harness produced an explicit success marker.

## Direct evidence and reproducibility

The exact source/log audit archive is **gt3_da02_same_process_reset_restaging_evidence_20261130.zip** (SHA-256 **aa272718cf48f296296983c058acc7b698339d74ed9056d213a7c24834d42c7b**), containing the full disposable harness, live run log and emulator-owned log, but no BIOS or copyrighted game data.

- Successful script SHA-256: **7784b1c7bd22c6195b345d699162a982ba5ed4621505af3a5ccc4c5e862003fe**
- Successful live run log SHA-256: **111cfda4df2bb49b1aa4e7689d8b06a3a7d6b107e281c9de33e61b4fcc504232**
- PCSX2 emulator log SHA-256: **e0289e55acfe1eee0882d93752b24ce9d83d60d3df8ce916b8603391de38e2ff**
- Emulator log: first 695 patches active at 19.1158 seconds; first 14 at 21.0526; F8 reset at about 78.213 with game ELF reloaded and EE recompiler reset; second 695 patches at 92.4506; second 14 at 94.3857.
- Both patches were explicitly removed/disabled between phases and before guest activation. This does NOT reverse memory writes.

No production source changes or redundant offline suite were needed for this live proof. The experimental native STATUS-ACK guest is unchanged; the existing managed relay, PFWE ACK and replay-rejection baseline remain intact.

## Interpretation: important distinction

**This verifies explicit same-process restoration of a new native adapter after a known VM reset without terminating or relaunching stock PCSX2.** It also proves that the new guest's generation check prevents an intentionally old-generation STATUS callback from reaching the game's native status handler.

It does NOT prove reset/save-state events can be detected if they occur entirely between two observations, or that a build-time generation identifier is an authenticated emulator reset epoch. Nor does it prove atomic execution/heap quiescence, safe failure rollback, safe recovery of outstanding native PFIM/PFIS or PFWE callbacks, unattended patch loader triggering, or original-game two-VM native multiplayer. The harness had external process ownership so any unexpected partial installation could be contained; the observed controlled success must NOT be generalized to user-owned persistent PCSX2 instances.

Keep **PR #38 draft**. The next essential design/qualification is guest-owned allocator reservation and a synchronized single-use hook activation/retirement contract on the stock patch-loader path. Only after that should full independent writable attachment and native two-VM sessions be enabled.
