# DA09: live original GT3 two-console PFIS race verified

**Date:** December 1, 2026. **Status:** verified original multiplayer
race-entry and sustained frame exchange; **finish/results not yet verified**.
All experiments were on disposable data-only game media and unmodified
stock PCSX2 2.9.129. The retail USA v1.10 GT3 program reported CRC
`8AA991B0`. Neither original disc image nor PCSX2 binary was modified.

## Live sequence

1. Two independent stock PCSX2 processes booted retail GT3 with separate
   PINE slots 28111 and 28112 and independent HostFS media/mailboxes.
   The per-console data-only loader installed the experimental
   `PDI1394.IRX` in each guest.
2. Both native original i.LINK clients bound PFIM/PFIS and received the real
   two-node STATUS; the games displayed distinct Console ID 1 / 2.
3. Navigating Arcade Mode -> i.LINK Battle and selecting **Compete** on
   both produced genuine original PFIM `1001000000000000` role messages.
   Both games advanced through **Waiting...** to Super Speedway course
   and car selection. Original race settings used two laps, automatic
   transmission and Racing mode.
4. Both games rendered the original Super Speedway *race HUD*. The host
   relay recorded **146 and 147 genuine PFIS requests** near race entry,
   later **over 3,500 on both consoles**, with simultaneous HostFS links
   connected and **zero original IOP PFIS callback failures**.
5. Keyboard controller Cross/accelerate was injected through XTest on
   each separate display; original speedometers responded from 0 mph
   to above 40 mph in both real game instances. Steering inputs also
   changed car headings and speed. The unattended cars subsequently
   encountered the oval's guardrails and remained on lap 1/2.
   **Neither two-lap finish nor results screen was demonstrated.**

These are real stock-emulator SIF responses and original game race HUD
observations, not the offline `RpcBus` simulator. There was no game-memory
forcing of lap count, car position, race state or finishing flags.

## HostFS two-slot transport correction

The late connection and race-loading aborts were reproducibly caused by
independent host/guest writers filling two mailbox records faster than
newest-only readers could consume them. Specifically, a guest original PFIM
DATA could be overwritten by a subsequent PONG before the Python host poll;
the host could also send a PFWE event while an IOP-origin DATA was in flight.

Experimental source fixes in this PR:
- `adapters/gt3/hostfs_bridge.py`: read both valid TX records in ascending
  sequence and process all unobserved frames, instead of silently skipping
  the older slot.
- `research/gt3/iop_hostfs_peer.c`: preserve the guest original DATA until
  the host acknowledges its TX sequence; bound PONG publication while it
  remains pending.
- `research/gt3/iop_hostfs_ioman.c`: keep the exact hostfs peer ABI layout.
- `tests/test_gt3_ioman_bridge.py`: compiled C regression coverage for
  crossing guest DATA, host heartbeat and original PFWE callback.

The rebuilt full MIPS-I experimental IRX compiled and the targeted
**77/77** tests passed. The revised IRX and corrected real Python host
transport were then validated with two concurrently running stock PCSX2
games reaching the same race and exchanging thousands of real PFIS frames.

## Evidence and limits

The disposable runtime generated
`/mnt/data/work/da09-trace-run4.jsonl` with per-console PFIM/PFIS
requests, host ACK sequence/age, host queue backlog, native IOP status,
callback counters and PFIS faults. No retail ISO/BIOS or proprietary
screenshots are committed.

The local full repository test discovery additionally had unrelated
baseline errors and should not be described as all-green; the reported
77 passes are the focused GT3 transport/build regressions.

The remaining goal is a sustained controller-driven two-lap race on the
original Super Speedway, with both untouched games displaying their
original results. Passing PFIS frames is a major synchronization milestone
but is not proof of race-completion correctness.
