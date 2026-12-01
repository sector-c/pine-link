# GT3 DA09: two actual stock-PCXS2 IOP peers and original EE topology

**2026-12-01, disposable research. Not a complete i.LINK session.**

Two actual stock PCSX2 2.9.129 Linux emulator processes, independently launched on isolated X displays and separate PINE ports 28111/28112, booted original unmodified GT3 USA v1.10 (CRC `8AA991B0`). The private game-specific data-only loader installed the independently built research DA09 `PDI1394.IRX` in both. Each kept its own private HostFS `PINEGT3.TX/RX` files and IOP generation, with a Python `HostFsRpcSession` connected to both. No replacement of the original game image or emulator binary, no borrowed unowned EE executable region.

**Live read-only original EE memory observations on both simultaneously running games:**

| Original EE address | Console A | Console B | Meaning |
|---|---|---|---|
| `0x004AB1F8` | `0x454E4950` | `0x454E4950` | Actual `PINE` GUID prefix |
| `0x004AB238` | `2` | `2` | Game's original Pdi1394Status nodeCount |
| `0x004AB23C` | `3` | `3` | Game's original nodeMask (both nodes) |
| `0x004AB1CC` | `0x000C4248` | `0x000C4248` | Non-null original EE PFIM server bind |
| `0x004AB1F4` | `0x000C42F4` | `0x000C42F4` | Non-null original EE PFIS server bind |

Both games simultaneously displayed the original **i.LINK Battle Settings** screen. This is a real two-node original-game STATUS callback and native SIF binding, substantially beyond the previous single-local-node DA07 milestone.

**Blocked at actual game connection barrier:** the Console ID slot remained blank, rather than displaying Compete/Broadcast. The independent IOP diagnostic spool recorded **PFIM callback count 0 and PFIS count 0 on both guests**, even though STATUS had been accepted and both EE SIF clients were non-null. HostFsRpcSession likewise recorded zero original G3RP PFIM/PFIS calls. We therefore do NOT claim that original `runConnectPage` key exchange, `runWaitOtherPage` barrier, racing or results worked.

**Follow-up hypotheses constrained by evidence:** original `pdi1394_send_msg` (which loops until `sceSifCheckStatRpc` is idle and `sceSifCallRpc` returns 0) may be blocked before the original IOP PFIM server is entered; alternatively, menu initialization may be blocked before `sendKey`. This is **not established**. Compare original EE client busy/queue state and first PFIM dispatch, using the game's known original call sites rather than inventing replies.

A controlled trial restored DA07's two native IOP SIF service queues, retaining DA09's single-flight relay and separate PFWE callback worker, and rebuilt a complete MIPS-I IRX (~21 KiB). The same two-node original EE STATUS and native binds appeared, but PFIM/PFIS remained zero. Thus merely merging or splitting SIF queues does **not** solve the barrier. A second trial placed dedicated original PFWE callbacks on a separate IOP worker to prevent potential host-file-pump deadlock; the same limitation remained. The worker and per-service diagnostic counters are preserved in the research IRX to make the next cause observable.

The bounded HostFS connection also needed an idle PING from the host independent of RPC DATA; idle liveness support and regression tests were added on this branch. Previous sessions without a sustained heartbeat timed out.

**Local verification:** 59 focused Python/C regressions passed after the native worker changes; the experimental full IRX compiled for MIPS-I. Neither the test count nor the two-node STATUS evidence implies passing the i.LINK connect barrier.

No proprietary ISO, BIOS, screenshots, emulator binary, or game media was committed.

## EE-side first PFIM request is now distinguishable (2026-12-01)

The real GT3 USA v1.10 **retail** `sceSifCheckStatRpc` from the decompiled game kernel tests **`rec_id & 1`**, not the `rec_id & 2` test in modern PS2SDK. The existing read-only EE PFIM packet-state decoder has been corrected and its regression fixture changed to the actual occupied packet value `0x00020005` (free: `0x00020004`). This matters: a nonzero client packet pointer plus matching RPC ID and `0x20005` is a *real outstanding EE request*, not an idle client. Prior interpretations based on modern SDK bit semantics were misleading.

The original retail EE `pdi1394_send_msg` explicitly does `sceSifCheckStatRpc(&cdCtrl.rpcd)` before the outgoing PFIM call and retries while busy. During a previous two-stock-emulator i.LINK stall, the original `cdCtrl.paddr` pointed to the in-use EE packet with matching ID and `rec_id=0x20005`. Thus **an original EE SIF completion remained outstanding**, upstream of the IOP handler counters. This is stronger than concluding that the game never tried to send anything. It does not yet prove whether the in-flight packet is the first PFIM call or a still-in-flight binding operation. The queue and exact request-command fields must be captured together at the stall.

A separate live run with the experimental native queue telemetry recorded original PFIM/PFIS **bound** and two-node STATUS, but no callback, with `q0.start=0`, `q0.thread_id=0` and `s0.sid=0`. These unusual zero-valued native fields are not yet explained: C structs and the IOP loaded image may be affected by the experimental IRX packer or later game-side state. We must not manufacture a PFIM completion or infer a passed i.LINK barrier from this evidence.

**Important ABI constraint:** the stock GT3 retail IOP module imports thbase **1.01** `DelayThread` ordinal `0x21` and `GetSystemTime` `0x22`; modern PS2SDK's thbase **1.02** ordinals `0x1f` and `0x20` are incompatible. They were briefly trialed then reverted after the existing retail-ABI regression showed they lead to a black-screen boot. Do not copy modern SDK ordinals into this live module.

## Additional two-real-emulator IOP SIF qualification (2026-12-01)

The previous dedicated-PFIM native SIF queue experiment left its `q0` worker inert after just one poll, whereas the independent PFIS queue continued polling. To distinguish an inert worker from an EE call not reaching SIF, a disposable **combined native SIF queue** experiment registered **both** original PFIM/PFIS server objects on one SIF queue and called real `sceSifGetNextRequest` / `sceSifExecRequest` in the server worker. No synthetic data or completion is emitted. With stock PCSX2 2.9.129 and separate real GT3 USA 1.10 game guests, both original EE clients bound to their respective native IOP servers, both received the exact two-node STATUS, and the common IOP queue polled for **more than 60,000 iterations in each guest** with no PFIM handler dispatch. PFIM callbacks and PFIS callbacks remained zero. That is a real worker-liveness improvement but **does not pass the original connect barrier**.

We also tested runtime **64-byte-aligned** IOP PFIM/PFIS SIF DMA destinations rather than trusting IRX section alignment. The original EE client saw the aligned IOP target on its actual SIF packet, but still did not complete a PFIM call; **DMA alignment alone is not sufficient**.

The investigation found a further reproducible issue **prior to any original EE PFIM request**: the live IOP diagnostic snapshot of `s0.sid` (the native PFIM server object's required `0x4D494650` fourcc) became `0xC121F283` in both guests of one build, and `0x00000000` in both guests after adding instrumentation. The original EE PFIM service had bound correctly before this happened, and the PFIS server SID remained `0x53494650`. More targeted instrumentation records the PFIM SID as valid **at registration**, **after the first SIF queue poll** and **when the HostFS worker opens**, while later snapshots show an invalid SID; a loop-side change counter has not fired. The discrepancy is not yet explained. It may represent module relocation/coherency aliasing, overlapping memory, or external corruption, and should not be attributed to any one cause without direct IOP memory evidence.

A separate controlled build explicitly initialized the PFIM server object in the ELF **.data** section instead of **.bss**. The same later invalid live SID was observed with two real original GT3 guests. Moving the object out of zero-initialized storage did **not** resolve the problem. Initial import ordinal substitutions using newer PS2SDK thbase were rejected because the original retail module uses thbase 1.01 and black-screened with the newer slots.

For the first original EE SIF outbound PFIM request in the i.LINK menu, the native retail EE packet is observed with `SIF_CMDC_RPC_CALL = 0x8000000A`, `selector = 0`, `size = 8`, the IOP PFIM server pointer returned by real binding, and `rec_id=0x20005` (real in-use packet per original GT3 kernel). The call is pending with **no matching IOP PFIM handler dispatch**. This is the remaining critical execution boundary; two-node STATUS alone is not equivalent to a connected network session.

The combined-queue, runtime-alignment and telemetry changes were pushed as **experimental research** to this draft PR, not main. Next verification must distinguish a malformed EE -> IOP SIF packet dispatch, a bad SIF server pointer, and IOP module relocation/global-data corruption. The original ISO, BIOS and emulator are unchanged.

## Decisive IRX relocation discovery and repaired two-console STATUS (2026-12-01)

**Confirmed root cause of much earlier contradictory SIF queue telemetry:** the DA09 experimental `pack_irx_experiment.py` emitted Clang/LLD standalone `R_MIPS_LO16` relocations unchanged. The original IOP loader applies `R_MIPS_HI16` only together with the next adjacent `R_MIPS_LO16`, and **ignores standalone `LO16`**. Because the linker emits one HI16 (LUI) reused by multiple LO16 references, unrelocated low halves resolved global-variable reads and writes to an unrelated address.

A live read of an initialized witness `qtid_witness.begin` should have returned the unique word `0x57495431`, but returned `0x51503132`, the *actual value of another canary belonging to the native SIF queue fence*. The intended address was **0x000C49B0** and the aliased canary was **0x000C4A80**, a gap of **0xD0 (208 bytes)**. The loaded IRX base was **0x000BFF30**, whose low half is `0xFF30`, so the lost relocation produced exactly the observed `0xD0` displacement after 16-bit wrap. This is strong, reproducible evidence of the relocation error. It invalidates earlier conclusions that identical BSS values proved external corruption of PFIM IDs or queue state.

**Repair:** convert standalone MIPS LO16 entries to the original IOP loader-supported `R_MIPS_16` format, validating immediately-adjacent HI16/LO16 symbol pairing, and record repair counts in the pack manifest. The local complete IRX build corrected **38 standalone low-half relocations**. In independent real dual-stock-PCSX2 experiments, the corrected binary booted both original GT3 games, both `HostFsRpcSession` peers entered connected state, **both original EE STATUS callbacks were accepted**, and the native PFIM server ID was stable. Each peer exchanged genuine host-to-IOP PING/PONG with matching receive and transmit sequence 5, and neither reported a HostFS fault. The corrected build did **not** require altering the game ISO, EE executable or stock emulator binary.

The visible `0x017F9B4D` thread ID in a later SIF queue capture must no longer be asserted to be corruption solely from its unusual magnitude. The earlier `0x50` was recorded through a loader-aliased global; the new initialized-data witness and verified relocations must be treated as the more credible source.

**Remaining:** on both real guests, PFIM and PFIS handler counts were still **zero** in the initial 20-second postboot snapshots; the real i.LINK connect-key page and actual outgoing PFIM request must be tested with the relocation-fixed IRX. The repaired IRX packing is an experimental, constrained relocation fix, not yet fully qualified for every possible IRX load base or proven to produce an end-to-end i.LINK race.

Local focused regression suite after the experiment: **24/24** tests in `tests/test_gt3_iop*.py` passed. Draft PR #67 carries the packer and relocation-stream regression checks.

## **Original two-console i.LINK identity and PFIM exchanges finally work** (2026-12-01, live stock PCSX2)

With the fixed Clang/LLD extra-LO16 IRX packer, we conducted a fresh, simultaneous real-original-game run using two isolated stock PCSX2 2.9.129 processes (GT3 USA v1.10) and a single two-peer `HostFsRpcSession`. Both original EE games received STATUS with nodeCount=2/mask=3; each IOP peer remained connected through authentic HostFS PING/PONG. We navigated the **actual original game menus** (not memory forcing) to Arcade Mode -> i.LINK Battle using keyboard-mapped controller buttons.

**Previously impossible original-game state now independently observed on both machines:**
- Console A screen: **i.LINK Battle Settings; Console ID 2**, original choices **Compete** and **Broadcast**.
- Console B screen: **i.LINK Battle Settings; Console ID 1**, original choices **Compete** and **Broadcast**.
- IOP native PFIM callback counts at that moment: **A 105, B 36**, compared with **zero in every previous DA09 run**.
- Host `RpcBus` logged **104 actual original PFIM requests from A, 35 from B**. These are authentic EE->IOP SIF calls forwarded over HostFS to the paired host bus; the extra callback counts include subsequent original activity. PFIS calls remained zero at this menu stage.

This is first **actual original in-game remote console identity, key/control traffic and SIF-service forwarding** demonstrated on two stock PCSX2 guests without a patched emulator or altered original executable. Screenshots and local full relay logs are captured in the disposable test runtime; no copyrighted game media was committed.

**Next barrier is later:** selecting original **Compete** on both showed the original game screen **Waiting...**, then the relay aborted before race selection. IOP live status recorded `gt3_live_phase=5` (aborted) and `gt3_live_fault=1`, with PFIM failure count A=1 B=2 and PFIS still zero. Original `gt3_live_call` has a seven-second SIF wait and marks the IRX connection poisoned when the outstanding host response does not arrive. Host subsequently closed the transport, reporting `GT3 IOP transport lost or restarted during RPC session`. From the log this is **not proof** of the initial connect failure; that earlier milestone is passed. Next investigation must distinguish a HostFS response/delivery stall from native EE PFWE callback congestion at the **WaitOther barrier** and then actually complete PFIS race exchanges.

**Test evidence**: local 24 focused Python/MIPS-I tests passed after LO16 repair; two original simultaneous GT3 guests completed the actual i.LINK identity UI, not a complete barrier or race. PR remains draft; main unchanged.

## 11:36 AM checkpoint: eliminate a newly introduced two-peer SIF reply deadlock

The first host-side attempted backpressure implementation conditioned the delivery of an original synchronous PFIM RESPONSE to peer A on **all pending PFWE callbacks to B being delivered**; it did the same symmetrically for peer B. If both original EE clients submitted PFIM simultaneously, each needed its reply to continue processing callbacks, so **neither reply was eligible for transport**. This is an actual algorithmic deadlock in `HostFsRpcSession._eligible_urgent`, independent of whether the coalescing experiment succeeds.

Correction: never gate original PFIM/PFIS RPC replies behind an unrelated peer's callback state. Preserve host per-peer one-in-flight HostFS DATA serialization and callback FIFO, but permit urgent replies as soon as that guest's own transport can accept one. An isolated regression reproduces both peers having queued callbacks, both having outstanding synchronous original PFIM responses and both `callback_inflight=True`, and proves **both urgent responses are eligible and dispatched first**. Actual selected-key duplicate reduction remains opt-in and bounded to previously observed `4002000000000000` requests, and is not a substitute for actual protocol progress.

**Local verification:** `python -m unittest tests.test_gt3_hostfs_rpc tests.test_gt3_session_key_announcements -q` completed **35 tests, all passed** against the branch's local research tree patched with the same change. The live opt-in coalescing run at 11:36 had only two HostFS-connected initial title screens and zero PFIM requests; that run **does not** qualify gameplay or the waiting barrier. Two previously captured original Console IDs 1/2 and native PFIM activity remain verified, but the later barrier and complete PFIS exchange remain unverified.

## Next post-PFIM barrier hardening: preserve callbacks under genuine key bursts

The two original GT3 instances reached actual console identities **1 and 2** and forwarded a measured **104 and 35 real PFIM requests** before a later transport fault. The previous live research IRX used **one** pending PFWE callback slot: `live_pfwe()` returned a fatal error whenever an earlier PFWE `sceSifCallRpc` had not completed. Yet HostFS `PONG` acknowledges only that a mailbox frame was consumed, not that the original EE processed the callback. During repeated native `sendKey`/message forwarding, a subsequent authentic PFWE MESSAGE could therefore arrive while the first callback was still busy, poisoning the entire GT3 link even though no payload was malformed.

A new **research-only fixed 64-entry PFWE FIFO** preserves the exact original STATUS/MESSAGE/RESET callback selector and full payload in order. Producer publication occurs after the slot data and a compiler barrier; the sole PFWE worker advances the head only **after** the synchronous original EE `sceSifCallRpc` returns. If the FIFO reaches capacity it explicitly rejects the event instead of losing control information. Original stack-owned SIF DMA data and the no-fabricated-peer policy remain. A host-side test-only IRX equivalent compiled successfully as MIPS-I using the repaired LO16 packer (approximately 26 KiB), and local targeted GT3 module, relay, HostFS and import tests passed (48 tests across the five targeted suites). The actual branch's PFWE FIFO assertions have also been updated.

**Not yet a verified barrier fix.** The initial dual-emulator exploratory FIFO boot encountered a host challenge race while one emulator was still entering GT3, then a new host session connected to both actual emulators for 30 seconds. Both guests were still in their introductory/title sequences, and the run did not exercise the original PFIM WaitOther barrier or PFIS. Do not equate a successful two-peer HostFS handshake or new FIFO compilation with completing a real GT3 multiplayer session. The next decisive qualification is to capture FIFO `enqueued/completed/overflow`, the native PFIM reply count, and the original EE menu's barrier state during simultaneous Compete selections.

## Follow-up continuation: reset-generation cleanup and instrumented next test

A source-level HostFS bug has been corrected on this experimental branch.
On genuine PFIM RESET, `RpcBus._reset()` clears its own queued events, but
already-drained old MESSAGE/STATUS callbacks could remain in
`HostFsRpcSession.outbox` and be delivered **after** the new RESET/STATUS.
The host now discards only those *unsent* stale callbacks on a bus-generation
change. It preserves all urgent original PFIM/PFIS replies, and never
pretends to retract an already-sent mailbox frame. A targeted reset regression
was added. Four malformed MESSAGE fixtures in the host RPC tests were also
fixed to use actual 12-byte payloads, not 24-byte escaped strings.
This is a source correctness improvement, **not a live Waiting... fix claim**.

For the first reproducible FIFO-versus-host-ACK diagnosis, the experimental
relay runner now offers `--report-ms 500 --include-debug-spools` and reports
per-peer PINE/HostFS ACK age, synchronous-response backlog, original PFIS
pending status, reset generation, and opt-in duplicate-key policy counters.
When an *optional precreated* `PINEGT3.DBG` exists in each private HostFS
media directory, its original-IOP read-only diagnostic counters are sampled
with integrity markers: PFIM/PFIS calls/failures, the abort phase, registered
native SIF queue activity, and PFWE FIFO enqueue/completion/overflow.
The snapshot decoder rejected corrupt/torn synthetic fixtures and passed its
two local standalone unit tests. The full repo regression and real-console
retest are still required.

In this new isolated environment I extracted the supplied original GT3
USA 1.10 disc and stock PCSX2 2.9.129 from the user's multipart archives.
Two separate disposable stock PCSX2 profiles booted `PBPX_955.03`
simultaneously; both logs identified CRC `8AA991B0`, and both independently
accepted late PINE client connections through their own Linux Unix-domain
sockets `pcsx2.sock.28111` and `pcsx2.sock.28112` using distinct profile
paths. This verifies the *base emulator setup only*. The previously uploaded
complete DA09 branch source ZIP is not mounted in this new environment and
cannot be cloned here because outbound GitHub DNS is blocked. Therefore **the
replacement IRX was not compiled or injected into these two new guests**,
and there is no new genuine PFIM/PFIS race or results-screen evidence.

The decisive next controlled run is both IRX-installed original games entering
`Compete -> Waiting...` with a simultaneous trace of host ACK latency,
original SIF PFIM failures, and PFWE FIFO queue depth. This will identify
whether the original seven-second SIF timeout follows an unanswered HostFS
packet, a stalled original EE PFWE callback, or a different barrier branch.
Only a real PFIS exchange and both original results screens qualify success.
