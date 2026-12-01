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
