# Cobra JP: controlled late-retry writer experiments (2026-12-01)

**Status: late original ACK/ENQ exchange demonstrated in a disposable guest;
full safe reader and printer recovery NOT achieved.** No production reader
hot-attach, reset, changed admission policy, or implicit guest writes are
authorized by this report. Mainline user testing remains unaffected.

## Setup and isolation

Five independent Cobra JP CBR1 v0.2.22 Linux PCSX2x6 boot attempts used
separate temporary emulator profiles, card directories and Unix PINE
sockets, distinct from the user's already-running primary emulator.
The repeat experiments changed only the disposable guest IOP UART
transmit-budget instructions where explicitly noted, and delivered
the isolated research reader model's original-command-derived ACK/ENQ
responses into the original IOP RX ring.

Original IOP UART structure and five `acUartRead` code words were
rechecked before any publisher writes. Patch experiments verified the
exact three original 16-byte TX-budget instruction words and read back
the single replacement set of 255-byte-limit words. The bridge never
manually advanced guest TX cursors, wrote EE card state, or injected
success values into the game's service menus. Failure stopped that
disposable writer and the VM was then shut down.

The research reader model used an earlier simplified Python C1231LR
test harness, **not** the current bundled production reader model.
These tests measure the original UART and game continuation only.
No user's actual magnetic player card, image or SRAM was edited.

## Results

| Condition | Real guest interaction | Outcome |
|---|---|---|
| Original first initialization, guarded TX workaround installed while fresh | `0x10` initialization, 32 original `0x7A` font registrations and three `0x80` eject commands | Stable through the 44-second bridge control; no cursor exception |
| **Miss** the first `0x10`, witness the next at TX 18/18, patch **immediately after** the second frame | Real `0x10` → model `0x06` ACK → guest `0x05` ENQ → model `0x10` RPS 30/30/30 | Original RX consumer reached 9/9, then font path produced **TX producer 306 with declared capacity 256** |
| **Miss** two inits, witness second, install patch while TX idle at 18/18, join third at 27/27 | ACK, guest ENQ and status consumed, subsequent font start | Same fail-closed guard: **TX producer 315**, over cap 256 |
| **Miss** first init, install patch while TX idle at 9/9, join witnessed second at 18/18 | ACK/status consumed, font start | Same failure: **TX producer 306**, over cap 256 |
| Join witnessed third init without touching original IOP TX instruction words | ACK/status consumed, font start | First 81-byte `0x7A` packet incomplete; unpatched original lacks the TX-empty IRQ needed to drain it |

The two confirmed capacity errors had original UART state marker
`0x004E2111`, original TX pointer `0x05B400`, advertised TX capacity
`256`, and valid original RX pointer/capacity. They were not simply
missing UART modules. TX counter examples: `consumer=6, producer=306`
or `consumer=15, producer=315`.

The bridge wrote the 1-byte ACK and 8-byte status into RX in order.
After publication, **original guest RX consumer advanced to 9 and
matched RX producer 9**, proving that the guest consumed both responses.
In patch-enabled late trials the guest also transmitted a subsequent
original ENQ and began original font registration. This improves the
previous feasibility finding: Cobra can act on late initialization,
but card/print functionality was not recovered.

## Additional read-only EE observation

A separate no-writer JP boot sampled the exact original MIPS getter
words at `0x002EAA20/30/40/50` and observed five genuine original
`0x10` TX retries while RX remained 0. A candidate EE state region
derived from a prior EX GP estimate and JP relative offsets remained
zero during these retries. **The JP GP base was not obtained from a
trusted guest CPU register or a trusted ELF register-info record.**
Therefore zero values at these guessed data addresses do **not** prove
the game's operation state was idle or waiting; they remain diagnostic
candidates only.

## Technical interpretation and hard safety gate

The unsuccessful patch trials are NOT evidence that the original game
never accepts a late reader: it demonstrably consumes ACK and status
and proceeds toward printer-font transfer. They DO show that neither
moving the TX workaround one retry earlier, nor installing it in the
apparently idle gap, qualifies safe recovery of the subsequent TX ring.
The failure may involve an original guest TX producer lifecycle that
becomes inconsistent after an unanswered earlier initialization,
a timing/reentrancy race, or limitations of the simplified research
bridge. **Root cause is not yet established.**

Do not relax `_check_globals` by taking `tx_prod % 256` or manually
resetting TX cursors to disguise the error. Do not inject stale
`0x10` ACKs. Do not enable late join automatically on Windows or
on shared Cobra gameplay clients. Preserve normal early-reader startup
as the working path.

## Next decisive engineering gates

1. Trace the exact JP/EX original IOP transmit-producer update code at
   the transition from successful `0x10` status to the first `0x7A`
   font transfer. Compare **early control** and **late-retry** cursor
   states at higher resolution using the same pinned PINE connection.
2. Determine the real guest IOP transmit queue wrap/capacity contract;
   identify whether `producer=306/315` is a transient invalid
   intermediate or a durable producer overflow. Keep the writer
   quarantined on either until the source contract is proven.
3. Derive the JP EE reader state GP from trusted executable/debug
   evidence. Confirm whether the game still offers a native restart/
   retry path through its own original `init_uart`/`init_rw` RPCs.
4. Integrate late admission only after the original game reaches a
   **verified fresh, quiesced** reader state and the restricted owner
   adapter survives font uploads, `0xB0`, `0x53`, `0x33`, and
   `0x80` in separate EX and JP live trials.

**All write tests were isolated disposable experiments.** No changes
to `hub/reader_auto.py`, `hub/reader_lease.py` or mainline reader
writer are introduced by this research branch.


## Follow-up: original IOP send routine and stricter counter qualification

A separately booted **read-only** JP guest provided 5 KiB of verified
original resident IOP UART code. The private IOP byte snapshot was not
committed or distributed. Disassembling the original MIPS code confirms:

- The serial-output routine at IOP `0x05EF84` reads the two TX
  indices at global structure offsets `+0x18` and `+0x1C`.
- At `0x05EFAC` and `0x05EFC8`, it uses the original 16-byte
  transfer budget. It advances the UART drain index stored at
  `global + 0x1C` via `0x05F058`.
- The original return-threshold check at `0x05F05C` likewise
  uses 16. These are exactly the three instruction guards used
  by PiNE.LINK's existing early-start IOP workaround.
- This distinction matters: field `+0x18` holds bytes queued
  toward the UART, while `+0x1C` is the drain cursor. The older
  bridge labels are positional and can obscure this distinction.
  The bridge samples `+0x1C` to observe physically drained bytes.

A post-failure **new, read-only PINE connection** observed the original
guest after the late writer had disconnected, without further writes:

| Seconds from isolated launch | TX index at +0x18 | TX index at +0x1C |
|---:|---:|---:|
| 29.971 | 6 | **306 (out of bounds)** |
| 30.746 | 87 | **66 (back in bounds)** |
| 31.800 | 168 | **82 (in bounds)** |

Thus the bad drain index is **not necessarily permanent**, but it
persisted long enough to be observed by an ordinary PINE client.
Treating `306` as merely `306 % 256` or publishing more responses
during that interval would discard ownership/bytes and is **not safe**.
Fail-closed behavior is still required until the source of this
transient overshoot is understood.

To test whether the maximum 255-byte drain budget is itself the cause,
the disposable late-join harness repeated the original one-shot,
source-verified three-word patch with smaller synchronized limits:

| IOP send budget | Original completed font `0x7A` packets before failure | First observed out-of-range +0x1C |
|---:|---:|---:|
| 255 | 0 | 306 |
| 128 | 1 | 307 |
| 96 | 3 | 265 |
| 82 | 2 | 297 |
| 16 (unmodified) | No complete printer initialization; incomplete 81-byte font stream | No out-of-range error observed before bounded abort |

All patched late variants first consumed the real `0x10` ACK and
status, and the 96-byte budget also delivered real font ACK/status
cycles with guest RX consumer advancing to 36. Smaller budgets
**improve partial progress in some trials but do not remove the
cursor hazard**, and results are not strictly monotonic. The earlier
fresh-boot 255-byte control completed 32 original font registrations
and several eject commands in the same simplified bridge.

The 20 synthetic `LateInitWitness` tests now explicitly reject both
out-of-range TX cursors and preexisting RX activity, including cases
where an out-of-bounds pointer later normalizes. **No automatic late
writer is qualified or enabled by these tests.**

**Refined next question:** Why does the original TX drain index
temporarily exceed its advertised 256-byte ring only after earlier
initialization was missed, and how can a future adapter rejoin at a
*verified native UART quiescence/reinitialization* boundary without
losing font bytes? More aggressive PINE polling or treating malformed
indices as valid is not an adequate fix.


## December 1 additional controls: IOP interpreter late join succeeds

A new, separately isolated JP CBR1 experiment repeated the second-retry
late join with **the same disposable simplified C1231LR research model and
a guarded 96-byte IOP TX patch**. The only intended emulator execution
setting difference was in that private PCSX2x6 profile:

```ini
[EmuCore/CPU/Recompiler]
EnableIOP = false
```

The **stock PCSX2x6 v0.2.22** emulog confirmed
`[Unsafe Settings] IOP Recompiler is not enabled`. No emulator binary
was rebuilt, no original game files or dongles edited, and no existing
user-running instance or normal PiNE.LINK main process contacted.

For reproducibility, these two *disposable, separate-profile* runs used
the same lab bridge and the same fixed, original-code-checked
96-byte TX-budget substitution, after the first original init had been
consumed at **9/9**, and joined on the original second init **18/18**:

| Variable | IOP JIT enabled | IOP JIT disabled |
|---|---|---|
| Fresh original second `0x10` retry | Witnessed | Witnessed |
| Original ACK + 8-byte status | Consumed | Consumed |
| Original complete `0x7A` font commands | **3** | **32** |
| Original `0x80` ejection commands | 0 | **3** |
| Out-of-bounds TX drain index | **265 / capacity 256** | **None observed** |
| Bridge outcome | Guard rejection | **Ordinary bounded 85-second completion, no exception** |
| Emulator termination | Disposable cleanup | Disposable cleanup, return 0 |

The JIT-enabled detailed run sampled original UART indices and
independently re-read the **same invalid index 265 twice** at 33.2225
seconds elapsed (writer index 78, drain index 265, RX 36/36).
The preceding original TX writer index moved in 81-byte font intervals
(100→181→6→7→8→9→90→91→172→253→78).
The invalid value is not a product of a single torn PINE read.

The interpreter run instead observed TX writer and drain frequently
equal (e.g. 100/100 after the first 81-byte font), maintaining original
ring bounds while ACK, status and font registrations progressed. Its
bridge completion counter was `{0x10:1, 0x7A:32, 0x80:3}`, and the
emulator itself exited normally after the isolated test cleanup.

### Exact original TX-drain algorithm: 327,680 cases

The original, read-only resident JP MIPS disassembly for
`0x05EF84..0x05F064` bounds the send index from the TX writer,
TX drain, capacity and transmit budget. The source-reflected
`research/loco/stock_uart_tx_index_model.py` is an **offline model**,
not instrumented IOP execution. The companion unit tests exhaust
all **256 × 256 starting writer/drain index pairs**, for each budget
`16, 82, 96, 128, 255`. All **327,680 tested combinations**
keep the resulting drain index within `[0, 255]`.
The model also rejects `265` outright as an invalid input, rather
than modulo-normalizing it.

This means the observed `265` cannot be explained by that
**sequential model from valid stable starting values**. It could
instead involve stale or mixed recompiled code, guest execution
concurrency, an alternate source of index writes, a different runtime
precondition, or transport/bridge timing. The controlled interpreter
difference makes **IOP recompiler/live guest patch timing a strong
candidate**, NOT a proven root cause. Its successful initialization
does not yet prove genuine gameplay card read/write/print.

### Original PCSX2x6 implementation check

The original tagged emulator source
`PS2Homebrew-arcade/pcsx2x6` `v0.2.22` has:
- `pcsx2/PINE.cpp`: `MsgWrite32` calls `memWrite32` for a valid VM.
- `pcsx2/IopMem.cpp`: IOP RAM `iopMemWrite32` invokes
  `psxCpu->Clear(mem&~3, 1)` after a normal RAM word store.
- No PINE message to request atomic pause/resume or a guest reset fence.
  `MsgStatus` is observational, not a halt lease.

Thus ordinary RAM writes **request** IOP recompilation invalidation,
but those source paths do not prove safe synchronization with a
currently executing block. We must not claim an identified PCSX2
recompiler bug or a production-ready hot patch based solely on this
one guest timing control.

**Practical implication:** disabling the IOP recompiler *before game
boot* could be a research compatibility path for genuine late
handshake; it reduces performance and is not something PiNE.LINK should
silently change. The working early-start default reader path stays
unchanged in `main`. Late reader hot-attach remains unavailable until
the real bundled reader and subsequent `0xB0/0x53/0x33/0x80`
lifecycle work on both EX and JP, with original guest reset safety.


## Additional discriminator: JIT enabled, patch BEFORE first init, join second

A new paired, independently isolated **Cobra EX CBR2 and Cobra JP CBR1**
control kept the IOP recompiler **enabled** (`EnableIOP = true`)
and installed the same three **source-verified 96-byte limit**
instructions while the original IOP UART was initialized but **all
four TX/RX cursors were still 0**. The reader intentionally did **not**
answer the first original `0x10` initialization. It witnessed the
first request become consumed at TX `9/9` and only began forwarding
real reader responses upon the second original `0x10` at TX `18/18`.

| Trial | IOP CPU mode | When TX patch installed | When original reader joined | Fonts accepted | Original eject commands | Fatal TX cursor failure |
|---|---|---|---|---:|---:|---|
| EX | JIT **enabled** | Before first init, TX/RX 0 | Second genuine retry, TX 18/18 | **32** | **6** | **No** |
| JP | JIT **enabled** | Before first init, TX/RX 0 | Second genuine retry, TX 18/18 | **32** | **3** | **No** |
| EX previous | JIT enabled | After first init, TX 9/9 | Second genuine retry | 3 at 96-byte budget | 0 | **Yes** |
| JP previous | JIT enabled | After first init, TX 9/9 | Second genuine retry | 3 at 96-byte budget | 0 | **Yes** |
| EX+JP previous | IOP interpreter | After first init, TX 9/9 | Second genuine retry | **32 each** | 6/3 | **No** |

EX completed its entire bounded 86-second bridge run and its isolated
PCSX2 process exited normally. JP reached all 32 font registrations
and three ejections with no cursor-bound fault; its independent bounded
bridge ran to normal timeout. **The same simplified lab reader model**
was used in all rows; the tests did not navigate a full card read/write
service cycle or use the production hub lease.

The key result is that **late acknowledgement itself is compatible
with IOP JIT on both revisions**. The problematic path is **late
installation of the transmit-budget IOP code modification while JIT is
already executing those routines**, or an equivalent elapsed-game
state correlated with late patching. Installing the patch before the
first initialization allows the subsequent second-retry handshake to
proceed normally. The earlier interpreter-only successful late
patches add independent evidence of a JIT-sensitive execution/cache
timing interaction.

This does not prove the exact PCSX2 dynamic recompiler defect and does
NOT justify installing code while already executing. A JIT-enabled
guest that has **already missed its first init** remains **unsafe to
patch late** under current mainline reader admission. Disabling
recompilation in an isolated emulator profile *before boot* is a
**potential opt-in research compatibility route**, not an automatic
configuration change PiNE.LINK can silently impose after a game has
started.

Both controls left every project user's primary emulator, game files,
save cards and released `main` untouched.


## Fully late workaround installation in JP interpreter mode

A new independent disposable **JP CBR1** trial went beyond the earlier
"patch after first init, join second" experiments:

1. Start the original PCSX2x6 VM with **IOP interpreter preconfigured**.
2. Allow the original first nine-byte `0x10` to be transmitted and
   consumed with no reader connection or code modification.
3. Observe the **second** complete, checksum-checked `0x10` at TX
   drain/queue indices `18/18`, with original RX indices zero.
4. Double-read original TX bytes, compare all original UART code words,
   require stable original counters, install the three exact guarded
   96-byte TX budget words **after the second request was transmitted**,
   and immediately forward that **same second request** to the model.
5. Use only original guest-generated ENQs to obtain status; no forged
   player-success state, manual TX index adjustment, or consumed
   stale request.

**Result:** the original guest consumed its initial ACK/status and
completed **32 original `0x7A` font uploads and three `0x80`
ejections** without a TX cursor fault or bridge exception. The
disposable bridge completed its full bounded **86-second** run with
`{0x10:1, 0x7A:32, 0x80:3}`, and the isolated emulator process exited
normally.

This is the clearest evidence so far that **genuine reader late
attachment is transport-feasible after a missed initial handshake**
with the IOP interpreter. It removes the requirement to have patched
IOP code before the *second* retry in this specific research profile.

It still does not qualify arbitrary late attachment under IOP JIT,
a real game-issued `0xB0/0x53/0x33` data cycle, the packaged hub
lease, a reset race, or Windows. The experiment used a simplified
isolated reader model. The mainline original-code and process-ownership
guards remain essential and must not be relaxed.


## December 1: independent archive-backed reproduction with verified System 256 BIOS

A further independently provisioned Linux PCSX2x6 v0.2.22 experiment
used the supplied split archival inputs, with an isolated per-run
`-datapath` profile and PINE Unix socket. The correct game entrypoint
is `NM00021.acgame`, which selects the System 256 board, the original
CBR1 `boot.elf`, its CHD, and the matching PS2 memory-card dongle.

**Important setup gate:** the archive contains both retail PS2 firmware
and original arcade firmware. A retail `scph39001.bin` BIOS reached
NTSC video mode but the original UART globals remained zero through
more than one minute of read-only polling; no original reader retries
could be tested. Using the supplied **System 256**
`EMUs/2x6/_BIOS/r27v1602f.8g` instead made the original game boot.
The emulator itself logged:
`BIOS Found: COH-H   System 256 20040519-145634`.
The companion `r27v1602f.7d` carries the earlier System 246C
`20021119-163841` identifier and was not used for these JP controls.
Retail BIOS progress to video initialization must NOT be mistaken for
functional Cobra boot.

### Original guest reader UART baseline (no writes)

The stock arcade BIOS, original CBR1 game and PINE read-only sampler
reproduced original UART initialization at IOP
`0x05FF40` (marker `0x004E2111`, original TX backing
`0x05B400`, original RX backing `0x05B500`, capacities 256/512).
The TX writer at `+0x18` and TX drain at `+0x1C` advanced together
through **9/9, 18/18, 27/27, 36/36, 45/45**, with no RX activity.
Transient unrelated IOP-memory values before the original UART
initialized were rejected as nonmatching state markers, not treated as
reader state. After the fifth init, no further retry was observed in
the bounded trace.

### Disposable writer: 96-byte original IOP patch, second-retry join

Two additional independent CBR1 test profiles used the same restricted
research bridge and its limited ACK/status model, without any player's
card inventory or magnetic/print-source files. The bridge deliberately
**missed first original init**, verified the idle TX indices at 9/9
and empty RX, installed the three original-instruction-checked
96-byte TX budget substitutions there, and joined at the **fresh
second** checksum-verified original init at 18/18. It published
the reader ACK and status only in response to genuine commands and
original ENQ. Unknown command sequences rejected rather than
inventing card results.

| Comparison | IOP interpreter preconfigured | IOP recompiler enabled |
|---|---|---|
| Original CBR1 second init | Seen and answered | Seen and answered |
| First original 81-byte font packet | Received, ACK and status | Received; ACK delivered |
| Full original font registrations during bounded writer | **32** | **1** before strict host ordering rejection |
| Host result | Completed bounded 75-second bridge with no exception | Rejected a new transmitted command while prior ENQ response was still pending |
| Observed invalid TX cursor | **None** | **None before this particular bridge rejection** |
| Evidence of game continuation | Captured live active Cobra gameplay, visible score and remaining time | Not qualified |

For the successful interpreter trace, the counters had RX producer
and consumer at **297/297** after all 32 font ACK/ENQ/status cycles.
The 75-second laboratory writer recorded `{0x10:1, 0x7A:32}`;
**no original 0x80 eject command was observed within this specific
bounded writer interval**, unlike earlier, longer independent
experiments documented above. The live emulator image showed
original, running gameplay after successful font initialization.
This is evidence of continuation into game execution, **not** evidence
that the actual bundled card reader, card files, 0xB0/0x53/0x33 card
cycle, or card printing have been verified.

The JIT-enabled comparison confirmed the init exchange and first
font ACK but the original TX writer moved ahead of TX drain. The
lab bridge then rejected a new command while waiting for an
original ENQ from the previous request. A new **read-only PINE
connection after this abort** observed TX indices recovering/
remaining within the declared 256-byte bounds during its 12-second
sample (e.g. 19/19 to 26/26) and RX 10/10; this particular run
**did not reproduce** the previously measured transient 265/306
overflow. Therefore its stop is an **ordering/backpressure
observation with a deliberately strict laboratory bridge**, not
proof of a specific JIT defect. Do not conflate it with the older
out-of-bounds experiments or mark a card lifecycle successful.

### Follow-up: explicit portable PCSX2 profile detection

The research helper `research/loco/pcsx2_iop_execution.py` previously
inferred the PCSX2 settings directory only from HOME or
`XDG_CONFIG_HOME`. This missed independently isolated, portable
`-datapath /absolute/path` PCSX2 instances, even though their
actual setting and startup `emulog.txt` corroborate IOP execution
mode. The helper now resolves **one explicit absolute,
non-symlinked** `-datapath` argument from the corroborated process
command line, retaining the original environment fallback and
the existing process-generation, UID, timestamps, log identity,
and INI/log mode-agreement checks. New synthetic regression tests
reject relative, repeated, missing, malformed and symlinked
overrides. This observer remains **advisory read-only evidence**,
never a PINE writer lease or VM-reset synchronization.

The original cold-boot main reader remains unchanged. A general
late-attach release still needs a verified native quiescent handoff,
production C1231LR model, player card lifecycle on both revisions,
and resets/VM generation protection. All isolated test VMs were
terminated, no original uploaded firmware or CHD was modified,
and no player's real magnetic-card data was captured.


## Original JP EE retry state independently verified from live guest GP

An independent *read-only* stock emulator analysis addressed the central
unknown in the earlier report: the Japanese CBR1 main game's actual
`$gp`. The PCSX2x6 v0.2.22 Linux executable retains the
`_cpuRegistersPack` symbol (PIE relative offset `0x30E2890`).
With the guest running in an isolated process, a read-only inspection
of its native process mapping and emulated EE `GPR.r[28]`
(corresponding to MIPS `$gp`, 16 bytes per GPR in
`pcsx2/R5900.h`) observed **`0x005A20F0`** during the game thread.
This native side observation was **not an emulator patch**. The
register is not always valid when other guest tasks run, and the
native ELF offset is not portable to Windows/other PCSX2 builds.
The verified absolute guest EE offsets below do not require
production PiNE.LINK to read the native process.

The original guest EE code, fetched through unchanged PINE Read32,
contains these four getters:

| Original JP EE getter | Exact original opcode | Signed `$gp` displacement | Original JP EE field |
|---|---|---|---|
| `0x002EAA20` | `0x8F829410` | `-0x6BF0` | **`0x0059B500`** |
| `0x002EAA30` | `0x8F829408` | `-0x6BF8` | `0x0059B4F8` |
| `0x002EAA40` | `0x8F829404` | `-0x6BFC` | `0x0059B4F4` |
| `0x002EAA50` | `0x8F829400` | `-0x6C00` | `0x0059B4F0` |

The earlier guessed EX-derived GP address must **not** be reused for JP.

### Unanswered cold boot versus accepted second-retry response

An original **no-reader** disposable System 256 CBR1 boot,
sampled via PINE read-only, observed:

| Relative to PINE sampling | Original UART TX writer/drain | JP EE `0x59B500` | JP EE `0x59B4F4` |
|---:|---|---:|---:|
| 5.841s, original UART initialized | 0/0 | 0 | 0 |
| 13.774s, before first reader init | 0/0 | **1** | 0 |
| 15.320s, first init | 9/9 | **1** | 0 |
| 16.335–19.429s, four further retries | 18/18 → 45/45 | **1** | 0 |
| 20.443s, retries exhausted | 45/45 | **0** | **`0xFF`** |

A second disposable JP run enabled the **IOP interpreter before boot**,
deliberately missed the first init, patched the verified 96-byte
IOP budget words only after seeing 9/9, and joined a checksum-verified
fresh second original `0x10` retry. The same pinned PINE client
recorded the real EE fields during the research model's ACK/ENQ/status
exchange:

| Relative to bridge connection | Observed original JP EE four fields (`0x59B500`, `0x59B4F8`, `0x59B4F4`, `0x59B4F0`) | Stage |
|---:|---|---|
| 12.309s | 0 / 0 / 0 / 0 | Before card-reader init |
| 20.259s | **1** / 0 / 0 / 0 | Retry in progress, original TX still zero |
| 22.928s | **6 / 30 / 30 / 30** (hex) | Initial reader status consumed, first font transfer |
| 26.640s | **0 / 30 / 30 / 30** (hex) | After all 32 original font registrations |

The experiment completed its 103-second bounded run with
**1 original accepted 0x10**, **32 original 0x7A font packets**,
**RX writer/drain 297/297**, no pending response, no observed TX
index hazard and **no 0xFF timeout state**. No original 0x80 eject
was observed in this particular bounded run. Guest activity continued,
but the research model did NOT create or rewrite player-card data.

This is **direct, independently reproduced original EE evidence** that
an unanswered retry window and an accepted second-retry reader session
take distinct native game-state transitions, not merely distinct UART
ring history. It does **not** establish precise semantic names for all
four state fields, that the game is still waiting at an arbitrary
subframe instant, or an atomic reset/guest-execution fence.
A state flag of 1 plus a newly transmitted 0x10 is a **necessary
corroboration**, not automatic authorization for an RX publisher.

### Guarded JP EE research witness

`research/loco/cobra_jp_ee_retry_state.py` adds a small **read-only**
observer pinned to an existing PINE epoch, matching both the original
IOP reader fingerprint and the exact original JP EE getter instructions.
It double-reads the four JP fields and original UART cursors, refuses
unexpected/invalid cursor states, and classifies only **candidate**
retry states, timed-out retries, unchanged start, and pre-existing RX
ownership. Any uncertain concurrent sample is unclassified or rejected.
The module has no writer, patch, reset, hot-attach, or replay entrypoint
and explicitly rejects treating the JP evidence as an EX profile.

`research/loco/test_cobra_jp_ee_retry_state.py` contains **16 synthetic
regression tests**; all 16 were executed successfully in a local
research harness against byte-for-byte GitHub-identical observer/test
blobs, using the original UART probe read/check behavior. Their Git
blob SHA-1 values were verified against the uploaded research branch.
The PR workflow also now includes these tests. This source-level
regression is **not** a live ownership or Windows qualification.

**Production gate remains closed.** Arbitrary JIT-timed guest patching,
emulator reset safety, bundled production reader, real card
B0/53/33/80 interactions on JP and EX, and release startup
synchronization all remain to be demonstrated.


### Independent live run of the new JP EE observer itself

A further **no-reader, no-guest-write** stock JP CBR1 boot with System
256 BIOS and an isolated PCSX2x6 profile exercised the exact new
`JpEeRetryObserver` code, not just the prior manual state sampler.
The observer's original JP getter-code fingerprint and IOP original
UART checks passed while all guest memory accesses used PINE Read32.
The test-only transport shim used a fixed disposable socket; it is
**not** an attested hub epoch and cannot be treated as production
authorization. The observer remains unable to write.

| Relative observation | Observer classification | Original TX writer/drain | Original RX | EE flag `0x59B500` / error `0x59B4F4` |
|---:|---|---|---|---|
| 0.010s, before first request | `retry-active-candidate` | 0/0 | 0/0 | 1 / 0 |
| 0.864s | `retry-active-candidate` | 9/9 | 0/0 | 1 / 0 |
| 1.864s | `retry-active-candidate` | 18/18 | 0/0 | 1 / 0 |
| 2.944s | `retry-active-candidate` | 27/27 | 0/0 | 1 / 0 |
| 3.964s | `retry-active-candidate` | 36/36 | 0/0 | 1 / 0 |
| 4.988s | `retry-active-candidate` | 45/45 | 0/0 | 1 / 0 |
| 5.992s | **`unanswered-retries-exhausted`** | 45/45 | 0/0 | **0 / FF** |

A separate PINE connection to the successfully joined, now-quiescent
research-writer VM returned **`existing-reader-traffic`**, with
EE four fields `0/30/30/30`, TX `83/83`, RX `297/297`,
rather than mistaking its original history for a fresh reader session.

These live classifications corroborate the source-level tests but still
**do not** mean attaching at any arbitrary moment the retry flag reads
`1` is safe; sampling is non-atomic and an EE timeout may race the
observable fresh UART request. Automatic late writer admission remains
disabled.
