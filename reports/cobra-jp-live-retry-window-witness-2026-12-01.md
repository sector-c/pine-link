# Cobra JP: observed live initialization retries for a future late reader

**Status: read-only instrumentation only. No late writer admission was enabled.**

On 2026-12-01, a second, independently launched stock PCSX2x6 v0.2.22
Cobra JP guest used its own disposable XDG/PCSX2 profile, PINE socket and
card storage. The user's ongoing primary emulator was neither stopped
nor contacted. The isolated process was terminated cooperatively after
the trace. The diagnostic performed **PINE Read32 only**, without an
original card-reader connection, RX write, IOP instruction patch, or
synthesized initialization/reply. It sampled the **verified original IOP
UART globals** via the unchanged PINE socket at roughly 50 ms intervals.

## Reproducible observation

At approximately 21.04 seconds from process launch, the IOP UART was
initialized and code-fingerprint validated; all four original TX/RX
producer and consumer counters were 0. New reads of the original 256-byte
TX ring established:

| Elapsed (s) | TX consumer → producer | RX consumer → producer | New observed data |
|---:|---|---|---|
| 21.040 | 0 → 0 | 0 → 0 | Baseline only; no existing packet replay |
| 26.352 | 9 → 9 | 0 → 0 | One fresh original `0x10` initialization |
| 27.377 | 18 → 18 | 0 → 0 | Another fresh original `0x10` |
| 28.397 | 27 → 27 | 0 → 0 | Another fresh original `0x10` |
| 29.415 | 36 → 36 | 0 → 0 | Another fresh original `0x10` |
| 30.485 | 45 → 45 | 0 → 0 | Fifth fresh original `0x10` |
| ~57 | 45 → 45 | 0 → 0 | No new UART TX seen after the fifth |

Each event comprised **exactly** the original checksum-verified nine-byte
`02 07 10 00 00 00 31 03 25` frame. The source fingerprint matched
all five original `acUartRead` words; no unverified TX or original card
payload was sampled. The main trace made 740 stable UART samples and
observed five cursor increments. The TX consumer matched the producer
*after* every transmitted packet; this **does not** imply the EE game is
still awaiting a reply or that attaching is safe. The original frame's
visible buffer contents alone are also not valid new-traffic evidence.

**Timing qualification:** The JP retry window in this particular run
lasted approximately **4.13 seconds from first to fifth packet**, with
about **one second between retries**. Elapsed-from-process-launch times
depend on boot and emulation speed and are not hard-coded eligibility
windows. This is JP-only measurement, not confirmed EX or Windows timing.

## Second independent live run: the new witness itself

A third separately isolated Cobra JP process exercised the **actual
`LateInitWitness` implementation** rather than a standalone cursor
logger. Its PINE client rejected every command other than Read32 and
VM-status; the observer's Python source hash matched the GitHub branch.
The pre-start main project emulator and card reader were not contacted.

| Elapsed (s) | Witness report | Guest TX producer and consumer |
|---:|---|---:|
| 18.036 | baseline-only | 0 / 0 |
| 26.865 | witnessed-new-init #1 | 9 / 9 |
| 27.874 | witnessed-new-init #2 | 18 / 18 |
| 28.923 | witnessed-new-init #3 | 27 / 27 |
| 29.974 | witnessed-new-init #4 | 36 / 36 |
| 30.980 | witnessed-new-init #5 | 45 / 45 |

The observer made **775 PINE-backed samples**, completed with
**five real retry witnesses and zero extra witnesses**, and shut down
the isolated emulator cooperatively at 52 seconds. Its output was
gathered from the game's original UART counters; no RX, EE, or
IOP code writes were made.

The exact repository-module regression suite was also run locally
with **18/18 passing** synthetic tests using the same original UART
structure/constants. Test and module blob SHA-1s were compared against
the GitHub branch to ensure that the locally tested source was identical.
A run of these tests is NOT evidence that a real late writer successfully
connected or that its IOP patch could be installed safely mid-frame.

## Implemented offline safeguard: `LateInitWitness`

`research/loco/stock_uart_late_observer.py` is an unconnected
**read-only research component**, not a reader writer and not a
`--reader-auto` option. It accepts an already **pinned PINE client**,
establishes a baseline from stable original UART globals and code, and
tracks **new TX producer changes** only. It rejects previously active RX,
lost PINE generations, unexpected code, unknown TX command bytes,
oversized cursor jumps and reset/shutdown observations. It verifies
the new TX bytes with independent repeat reads and double-checks the
original queue counters before publishing a *diagnostic witness*.

In particular, an initial TX position of `9/9` with stale readable
`0x10` bytes produces only a baseline. A later TX move of `9→18`
with the exact frame produces a diagnostic **witnessed-new-init** event.
No new event is issued for unchanged producer positions, regardless of
the ring's old contents. Full-wrap ABA remains theoretically ambiguous
because the original counters are modulo 256. This component therefore
**does not authorize late guest writes**.

Synthetic tests (18 passing locally) check stale frame exclusion, multiple/fragmented
retries, wraparound, unexpected TX data, corrupted checksums, RX owner
activity, original-code guard, process/PINE epoch drift, VM shutdown,
and non-atomic cursor/ring snapshots.

## Next stages before changing default reader startup

1. Run the witness with the already pinned hub PINE client during Cobra
   JP and EX boot, in the isolated research harness only, and confirm
   it reproduces the live trace without another simultaneous client.
2. Independently fingerprint the original EE-side reader timeout or
   active RPC initialization. **New TX is necessary, not sufficient**:
   the high-level game must still be awaiting a valid reader response.
3. Determine whether the bounded original TX-budget workaround can be
   safely installed after a newly observed retry without a concurrent
   guest instruction execution race. A normal PINE write has no atomic
   execution fence. Keep an independent disposable writer test with
   fail-closed timeouts.
4. Prove original `0x10` ACK, ENQ/status, `0xB0` dispense,
   `0x53` write, `0x33` readback, and `0x80` eject after late
   startup for JP and EX separately. Neither a received byte nor a
   service-menu display alone qualifies the full path.
5. For the case **after all five initialization retries**, identify
   an original, safe game-controlled reinitialization action. Never
   inject a stale TX frame or forge reader-success status to revive an
   already-failed service routine.
6. Validate shutdown/restart ownership. Same-process reset while a
   PINE UART writer is active remains **not safe**, and Windows combined
   Cobra multiplayer+reader is a separate unfinished milestone.

This PR intentionally has **zero changes** to
`hub/reader_auto.py`, `hub/reader_lease.py`,
`stock_uart_bridge_owner.py` or any default/card-playing protocol.
The user can continue testing main while this bounded observer work
is reviewed.


## Updated witness handoff cursor and execution-mode evidence

On a third isolated, stock Cobra JP boot, the updated no-write witness
recorded **776 PINE-backed Read32/VM-status samples** with precisely
five original initialization requests and **zero phantom frames**:

| Retry | Original new frame start in TX ring | TX drain after request |
|---:|---:|---:|
| 1 | 0 | 9 |
| 2 | 9 | 18 |
| 3 | 18 | 27 |
| 4 | 27 | 36 |
| 5 | 36 | 45 |

The new `new_init_start` field is populated only when an independently
re-read, complete **single** request was witnessed with stable, fully
consumed TX. Multiple requests in one sample, incomplete packets, and
unconsumed TX deliberately have no handoff hint. It is *diagnostic
metadata*, never a permission to write a response.

The research-only `research/loco/pcsx2_iop_execution.py` now
also inspects a **corroborated Linux emulator process generation**,
its `PCSX2x6/inis/PCSX2.ini` IOP setting, and the same profile's
`PCSX2x6/logs/emulog.txt` mode warning. It refuses changed
configuration files, stale logs, broken process evidence, ambiguous
profiles, symlinks and unsupported emulator versions. This can
**corroborate** an IOP interpreter trial but cannot independently
pause a guest, prove a JIT block is quiescent or authorize a live
IOP code patch.

Two fresh, disposable, original PCSX2x6 processes were checked against
the new inspector: the interpreter profile returned `interpreter`;
the JIT profile returned `recompiler`. The inspector only read
`/proc` and existing profile files and never contacted the original
game via PINE.

A local regression run now passes **35 focused Python tests** across
the witness (23), IOP-mode evidence (8) and source-level TX model (4).
Repository file SHA-1 blobs matched the locally exercised source.
No new default writer behavior was changed.
