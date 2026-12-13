# Ridge Racer V Arcade Battle (NM00001): i.LINK relay

Status: experimental, 2026-12-04. Linux, PCSX2x6 v0.2.22.
Engine: `system246-ilsock-relay-v1` (`engines/system246_ilsock_relay.py`).
Profile: `protocols/rrv.nm00001.link.protocol` (schema 6, pinned to the four
qualified executables below).

Labels: **[S]** static (disassembly of `START`), **[L]** live over PINE,
**[I]** inferred, not exercised.

## Use

1. Boot two PCSX2x6 instances, each with its own data path, PINE slot and
   SRAM file (`sram=` in the `.acgame`). `elf=START` (copied from the dongle),
   `mediasrc=NM00001.iso`, `media=DVD`, dongle `NM00001-RRV3A.ps2`.
2. Once per cabinet, in TEST MODE > GAME OPTIONS set **PCB ID** to 1 (LEFT) on
   one and 2 (RIGHT) on the other. ENTER is the Start button; on the value,
   Start enters edit, Down changes it, Start confirms; leave by EXIT. It is
   stored in SRAM byte +0x38 and survives restarts. [L]
3. `python pine_link.py --rrv-link <PINE endpoint A> <PINE endpoint B>`
   (any order; it can be started before the games boot). The game screens
   show "Link" under HARDWARE CONDITION when linked.

The Windows START_RELAY.cmd beta can select this exact build automatically. It checks the executable signatures and pins both PINE connections to distinct cabinet processes. Explicit two-endpoint mode remains available.

## How the game links [S]

`START` is a plain ELF, EE VA = file offset + 0x1FF000. Transport block
`B = 0x01F2FF60`.

| Item | Address | Notes |
|---|---|---|
| Init (`Init_ilink`) | 0x227298 | memsets the whole block (0x4A3E0 bytes from B), creates sockets 0/1/2, GUID, starts the rx thread |
| bind / connect / send-nowait / recv / recvfrom wrappers | 0x226B00 / 0x226B88 / 0x226D00 / 0x226ED0 / 0x226FE8 | call sites confirmed; internals not traced |
| Receive thread | 0x227590 | |
| Per-frame link service | 0x228040 | drain ring (0x227A90) -> process (0x228988) -> build payload (0x228228) -> stage (0x2278B8) -> transmit (0x227910) |
| Transport state | 0x01F2FF70 | 0 SINGLE, 1 CONNECT, 3 SYNC [L]. No writer of 2 found |
| rx count / loss counter | 0x01F2FF74 / 0x01F2FF84 | SYNC drops to SINGLE after 300 updates without the peer confirming [S] |
| Local GUID | 0x01F2FF94/98 | |
| Outgoing datagram | 0x01F32018 | 0x120 bytes: 20-byte header (type, frame, node, heard-flag, last peer frame) + 268-byte payload |
| Receive ring | 0x01F32204 | 600 entries, stride 0x1EC |
| Producer / consumer index | 0x01F7A324 / 0x01F7A328 | |
| Node ID | 0x00419980 (`& 0x3F`) cached at 0x01F32010 | RPC receive buffer, refreshed only after a native recvfrom |

Receive thread, per datagram: ring entry, rx count + 1, three bookkeeping
words (0x01F7A330/38/3C), producer index last. In SINGLE it uses recvfrom,
ignores its own GUID, stores the sender address and sets CONNECT; the next
transmit sends a type-2 announcement and sets SYNC. Payload command 6
(GSRESET) makes both sides reset the GS.

Under PCSX2x6 the ILSOCK receive never completes [L], so the thread stays
parked and never touches the ring. The engine does exactly the thread's work.

## Revisions

Every NM00001 dongle is a standard 8 MiB PS2 memory card image with ECC
(0x840000 bytes, `Sony PS2 Memory Card Format 1.2.0.0`), whether it is named
`.ps2` or `.bin`. It holds `boot.bin ACLOAD title.txt SERIAL START ACIOPRP
FPGA JVFIRM FONT RSPU2DRV`; only `START` differs between these revisions in
what the relay uses. All four load `\RRV1_A.;1` from the disc, so one
`NM00001.iso` serves every revision. [S]

| Revision | Region | START bytes | START sha256 | Link addresses |
|---|---|---|---|---|
| RRV3 Ver. A | region 3 (export) | 2,023,212 | `edeca30be7b6c7d219dfc5ae8dde6ba2ca477a6466398bb29467b63d28741971` | as above, live-tested [L] |
| RRV1 Ver. A | Japan | 2,023,212 | `f6fbbcfe5eaa864bf42f1d0c0ef51a3e849e0ae69e3a23eb99f68ae97c5e2f15` | identical to RRV3 Ver. A [S] |
| RRV1 Ver. B | Japan | 2,023,596 | `b76a3fe3b39c2eb73b2f59fbd4fa54027132a2725d78db6b3c4bc83b379b46d6` | code +0x28, data +0x180 [S] |
| RRV2 Ver. B | export | 2,023,596 | `c2152d400955b4224d5969d20a7c9653e0367423e6e91ee984918d9b18f90268` | code +0x28, data +0x180 [S] |

Method: each START was aligned against RRV3 Ver. A instruction by instruction
over 0x226400-0x229100 (opcode and registers compared, immediates of
`lui`/`addiu`/loads/stores/branches/jumps masked), then every data address was
recovered by following `lui` pairs on both sides. [S]

* **RRV1 Ver. A**: the transport, link service and payload code are the same
  instructions at the same addresses with the same data addresses. The only
  difference in the link code is the link start-up at 0x229080: RRV3 Ver. A
  stores 1 into settings word 0x01F28BC0 (+0x40), RRV1 Ver. A stores 0.
* **RRV1 Ver. B / RRV2 Ver. B** (identical link code to each other except the
  same +0x40 store, 1 on RRV2, 0 on RRV1): the transport functions moved by
  +0x28 (Init 0x2272C0, receive thread 0x2275B8, stage 0x2278E0, transmit
  0x227938, dequeue 0x227AB8, link service 0x228068), the payload builder and
  processor by +0x78 (0x2282A0, 0x228A00). The link service gained a debug
  print block and the payload processor copies one more settings record, both
  game-level; the datagram size (0x120), ring (600 x 0x1EC), loss timeout (300),
  structure offsets and node logic are unchanged. Every transport data address
  is 0x180 higher: block B = 0x01F300E0, state 0x01F300F0, transmit 0x01F32198,
  ring 0x01F32384, producer/consumer 0x01F7A4A4/0x01F7A4A8, node RPC buffer
  0x00419B00, node cache 0x01F32190, active PCB ID 0x01F0CB7C, saved PCB ID
  0x01F28D38 (still SRAM +0x38).

The relay identifies each guest by its revision's thirteen signature words
(twelve link words plus the start-up store above, which separates the two A
builds and the two B builds), requires the same revision on both consoles, and
uses that revision's map. Mixed pairs are refused before any write: their
payload handling differs (A vs B) or is unverified (Japan vs export).

The engine logic is unchanged for every revision; only the fingerprints and
the data shift are per revision. RRV1 Ver. A, RRV1 Ver. B and RRV2 Ver. B have
not yet been booted and linked under PCSX2x6.

## What has to differ between the two cabinets

* **PCB ID** (active side 0x01F0C9FC, saved 0x01F28BB8 / SRAM +0x38). Equal
  sides make both games fall back to their node ID. [S][L]
* **Node ID**. Payload +8 carries 0x01F0C9F8; if it equals the receiver's
  own, the receiver replaces its own with its node ID (0x228A04). Both
  emulated nodes report 0, so the games stayed on "The race is about to
  start!" / a white screen until PCB 2 got node 1. [L] The engine writes 1
  into 0x00419980 and 0x01F32010 on the PCB ID 2 console, only if both read
  0, verifies the readback, rebinds if a guest re-init clears them, and
  restores 0 on exit only if they still hold 1. No instruction is patched.
* GUIDs do **not** need to differ for the relay: the own-GUID check only
  applies to the native recvfrom source address, which the relay bypasses.

## Live results [L]

Three linked games on two VMs, the last one with the packaged `--rrv-link`
mode started before either game booted:

* Waits (no writes) while the games load, then until both have run
  `Init_ilink` and are staging datagrams.
* SINGLE -> CONNECT -> SYNC on both within a second; I/O TEST shows LINK.
* Car select and course select run in step; each car shows the other as
  1P / 2P; a late joiner (second cabinet coined 6 s later) joins.
* EE console log on both: `j_arc_game_start_job` (0x23E460),
  `j_arc_race_start_job` (0x23E4F8), `LinkTransData : BESTLAP/RANKING`,
  `j_arc_race_end_job` (0x23E818), `j_arc_game_end_job`.
* Linked results screen with both cars, then attract, still in SYNC.
* Session totals (one game): 11,538 / 11,564 datagrams each way, about 2%
  of samples rejected as torn, ring never full, loss counter 0-3.
* Stop: node words back to 0 on both, games drop to SINGLE by themselves.

Races ended by time-up (accelerator held, no steering automation), not by
three completed laps.

## Earlier static notes checked

| Claim | Result |
|---|---|
| Function addresses (init, wrappers, rx thread, stage, transmit) | confirmed [S] |
| State word, 300-update loss timeout, GUID words | confirmed [S][L] |
| GUIDs must differ | not needed by the relay (see above) |
| Side: SRAM +0x38, 0x01F28BB8, 0x01F0C9FC, node-ID fallback | confirmed [S][L]; the second collision on 0x01F0C9F8 was missing and was the real blocker |
| Settings record payload +0x68..0x93 from 0x01F28B8C | confirmed copy at 0x228390 [S] |
| Partner gameplay state 0x01F0C9D4 = payload +4 | confirmed [S][L] |
| Gameplay link flag 0x003E666C (gp-0x5004) | stayed 0 through every linked race [L]; not a usable link indicator |
| Requests 3/4/5 call 0x229260 with mode 2 | not checked |
| Race checkpoints 0x23E470 / 0x23E508 / 0x23E82C | confirmed, they print the `j_arc_*` lines above |

## Limitations

* The receiver-side GS reset of a GSRESET message is not reproduced; the
  state is set to SYNC as the thread would. Not triggered in testing. [I]
* Capture is polled; a datagram can be missed. Each payload repeats the
  sender's last four frames of per-frame records (+0x24, 4 x 8 bytes, from a
  60-frame history at 0x01F0D1A0 [S]), so up to three missed datagrams in a
  row are harmless. Four or more lose frames for good and the two races can
  drift apart (timer and car position differ between the screens). [I] The
  relay measures this at capture, before delivery. Each `RRV STATS` entry is
  one console. `rx` counts successful writes into its receive ring, and
  `ring_full` counts writes refused because that ring was full. `missed`,
  `max_gap` and `input_gaps` (gaps of 4+) describe the peer stream it was
  sent; a forward jump that skips 600 or more frames counts as a `stalls` entry (with
  `max_stall`), never as no gap; a backward jump counts as a `resets` entry;
  `fps` is that console's own frame-counter advance per wall second since the
  previous line (blank across a reset), for comparing game speed. It is an
  average: at the first visible split, compare the last matching line with the
  first divergent one; a new `input_gaps` or `stalls` event points at capture,
  a rise in `ring_full` with clean capture counters at delivery. The session ends with a warning if
  any gap reached four or any stall occurred. Zero gaps with a rising
  `ring_full` would point at delivery, not capture. The relay reads only the
  frame word until it changes, re-reads a torn datagram at once, and polls
  again without sleeping after a delivery. On Windows use Python
  3.11 or later, whose `time.sleep` is not rounded to the 15.6 ms timer.
* Live-tested on RRV3 Ver. A only; the other three revisions are static
  matches (see Revisions). Linux only.
* Both VMs ran at about 70% speed on a 4-core test host with the software
  renderer; the link stayed in step.
