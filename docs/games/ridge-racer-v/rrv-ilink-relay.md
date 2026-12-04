# Ridge Racer V Arcade Battle (NM00001, RRV3 Ver. A): i.LINK relay

Status: experimental, 2026-12-04. Linux, PCSX2x6 v0.2.22.
Engine: `system246-ilsock-relay-v1` (`engines/system246_ilsock_relay.py`).
Profile: `protocols/rrv.nm00001.link.protocol` (schema 6, pinned to this executable).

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

The Windows Start.cmd beta can select this exact build automatically. It checks the executable signatures and pins both PINE connections to distinct cabinet processes. Explicit two-endpoint mode remains available.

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
* Capture is polled; a datagram can be missed. The game tolerated it.
* Only RRV3 Ver. A `START` (sha256 edeca30b…1971). Linux only.
* Both VMs ran at about 70% speed on a 4-core test host with the software
  renderer; the link stayed in step.
