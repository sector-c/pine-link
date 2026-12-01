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
