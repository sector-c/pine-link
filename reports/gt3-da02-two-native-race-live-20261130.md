# DA02: native-resident GT3 race on two independent stock PCSX2 processes

**Research date:** 2026-11-30 America/Phoenix (early 2026-12-01 UTC). **Result:** Controlled two-native-peer race START and continuous original-game PFIS frames **PASSED**. Two-lap finish/result screen **NOT demonstrated**.

## Real independent emulators and observed gameplay

Two independently launched **unmodified PCSX2 2.9.129 Linux** processes used the user-provided original GT3 USA v1.10 ISO, separate disposable profiles, Xvfb displays and local PINE sockets **7651/7652**. Neither Cabinet Manager, .pnach/F9 executable patch loader nor a modified emulator was required. Controlled scratch setup used each game's **native memalign-owned 32 KiB arena** with the verified 3,952-byte retirement resident and original 14 hooks, restored original malloc instruction and guest-native bootstrap retirement (RTOK). The initial staging and separate four-code-word experimental resident patch each observed **zero CPU-thread scheduled nanoseconds** under debugger-stopped CPU-thread containment. These methods do **not** qualify unattended non-owning hot attachment.

Both original games entered i.LINK Battle, displayed separate console IDs and native **Compete/Broadcast** role selection, selected **Compete** and exchanged original PFIM control requests and MESSAGE/RESET callbacks. The driver then selected **Super Speedway**, **Class C**, **Toyota Altezza RS200**, **Automatic**, **Racing** through the original menus. The guest-side race sequence progressed to original **PFIS** traffic on both PCs. Console 1 visibly displayed the live **1st place, lap 1/2** race HUD on Super Speedway, and its speed advanced from **0 to 35 mph** after a bounded genuine keyboard acceleration input (elapsed lap time shown **0'20.833**). Console 2 generated continuous independent PFIS game frames but the retained visual still displayed its pre-race car camera. We **do not** claim a verified on-screen driving HUD for console 2 or a finished race.

### Final bounded relay measurements

| Measure | Independent VM1 | Independent VM2 |
|---|---:|---:|
| PCSX2 PID | 32543 | 32554 |
| PINE endpoint | 7651 | 7652 |
| Native guest allocation | 0x00933580 | 0x00996F40 |
| Adapter generation | 2351035783 | 2351035784 |
| PFIM original requests / completions | 1420 / 1420 | 1852 / 1852 |
| **PFIS original requests / completions** | **1849 / 1849** | **1848 / 1848** |
| Original PFIS frames submitted | 1849 | 1848 |
| PFIS failure / future / cancelled | 0 / 0 / 0 | 0 / 0 / 0 |
| Native PFWE STATUS | 2 | 2 |
| Native PFWE MESSAGE | 374 | 365 |
| Native PFWE RESET | 1 | 1 |
| Latest generation-bound returned ACK | 377 | 368 |
| Native worker fault | 0 | 0 |

Host topology generation 2, both games' original two-node status (node count 2, mask 3). The host observed **740 forwarded** original distinct/fresh control announcements and **2526 coalesced** repetitions with the previously tested 1-second refresh policy. All these are original game-originated PFIM/PFIS requests, not synthetic topology-only STATUS traffic. The bounded experiment stopped after **more than 65 seconds of bilateral PFIS progression**. The host's end-to-end result was `reached_race=true`, zero errors and **6,969 PFIM/PFIS completions**; it did **not** run the full two laps.

### Correction of first failed apparent MESSAGE trial

An earlier controlled trial merely replaced the two STATUS-only dispatch branches with NOPs. Its original native call remained **hardcoded STATUS selector -1 and length 76**, so initial MESSAGE/RESET ACKs were not authentic native MESSAGE/RESET handler invocations. That trial produced **zero PFIS**; it is retained as *negative* evidence, not a success.

In this **fresh** successful trial, an opt-in pre-worker-only research experiment identified **four uniquely audited MIPS code words** in each 3,952-byte adapter: the two selector/length branches (exact originals 0x15AE002A and 0x15AE0026) plus the handler argument loads (hardcoded selector 0x2404FFFF and size 0x2406004C). It replaced the branches with NOP and passed through **actual mailbox selector and length** (0x8D840A04 and 0x8D860A08). The host whitelisted only **STATUS -1 / 76 bytes, MESSAGE -4 / 12 bytes and RESET -2 / 0 bytes** with strict generation and sequential ACK validation. The original game's handler and established native PFWE STATUS/ACK/replay code otherwise stayed unchanged. The original games visibly negotiated race setup and generated PFIS after this fix, unlike the first invalid experiment.

Research-only **research/gt3/pfwe_multi_candidate.py** is an **offline-only** exact-source plan, requiring `confirm_disposable=True` and returning four code edits. It does **not** write to guest memory, patch executing code or authorize production attachment. A new test module verifies unique signatures, source equality, relocation, no double patch and fail-closed behavior. Exact committed blob hashes checked against live-tested local source: candidate `eb9f98dedfc77308627ac95a186b08cfef3b1afc`, tests `7496c7e60414c5d90c0e7d45590086b9e2c99870`.

## Evidence and regression

Evidence ZIP **gt3-da02-two-stock-native-race-evidence-20261130.zip** SHA-256 **39a5606910721b0b9daed8414a7efac983c17ff26984d8ab51fe6ae51d3cf300**, **38 entries**, verified per-file manifest. It includes both disposable setup JSON/logs, original guest patch proof, strict stamped host relay, full traffic observations, initial invalid trial logs, screenshots of role/course/car/actual race/keyboard-driven 35-mph car, scripts and focused tests. No proprietary game ISO, BIOS, original ELF, memory snapshot, savestate or emulator binary included.

**61 focused offline tests passed**, comprising 55 retained relay/mailbox/retirement/PFWE-ACK/lifecycle tests and six new strict-source callback-plan tests. Zero failures/errors; unchanged full suite not repeated. After the bounded host retired, separately owned disposable PCSX2 processes were terminated through SIGINT without forced kill and both observed in terminal zombie state. Only scratch-owned Xvfb processes were then signaled to stop; cgroup OOM and OOM-kill counters remained **0**. Detached emulator exact exit status was not retained.

## Decision

**Keep PR #38 draft, no production automatic executable writes or non-owning native installation.** This is a genuine **dual emulator original PFIM/PFWE/PFIS race start and driving on one console**, not a full race finish or proof of all gameplay synchronization. The stock PINE API provides no supported exclusive CPU/JIT/IOP/reset execution lease for safe arbitrary external hot-attach; zero CPU scheduling during the controlled ptrace-stopped trial is not full guest/IOP quiescence. Pending guest callback rollback, genuine crash/reset mid-commit, authenticated savestate epoch, safe hot-free, and Windows remain unqualified. Further tests: dual visual driving to finish/results, integration of the callback argument dispatch in a separate opt-in guest assembly build (rather than runtime instruction edits), then separately qualified safe non-owning bootstrap. Do not merge or enable production writes on the strength of this disposable run alone.
