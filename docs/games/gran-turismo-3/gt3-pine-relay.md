# GT3 PINE relay (no compiled helper)

Gran Turismo 3: A-Spec USA v1.10 (PBPX-95503 / CRC 8AA991B0) links two stock
PCSX2 instances through the normal PiNE.LINK hub, using only PINE memory reads
and writes. Engine: `gt3-pine-relay-v1` (`engines/gt3_pine_relay.py`).
Profile: `protocols/gt3.u.110.protocol` (schema 7). Status: experimental.

## Use

1. Start two PCSX2 instances with the original GT3 USA 1.10 disc, each with
   PINE enabled on its own slot (for example 28011 and 28012).
2. Run `python pine_link.py` (Linux) or double-click `START_RELAY.cmd` (Windows).
3. On both consoles choose **Arcade > i.LINK Battle**. The hub pairs the two
   consoles once both games have initialised their i.LINK message pool, and
   prints `GT3 TOPOLOGY written` for each. Both screens then show Console IDs
   1 and 2.
4. Pick Compete, course, car and settings as on real hardware.

Nothing needs to be paused, staged or launched by PiNE.LINK, and nothing is
compiled or allocated in the guest. Stop PiNE.LINK before resetting an
emulator or loading a save state.

## Why no helper is needed

PCSX2 runs the game's own `PDI1394.IRX`. It binds PFIM and PFIS and answers
the game normally, but it never sees another console on the bus. The old
managed route assumed the link had to be faked at the SIF RPC layer, so it
installed a 32 KiB compiled EE adapter that patched 14 words and ran its own
thread. The game's PFWE callbacks only write plain data that the game later
polls, so PiNE.LINK can write the same results directly.

| Part | What the engine does |
|---|---|
| Topology (PFWE STATUS) | Writes the 0x4C-byte bus status block at `0x004AB1F8` (own GUID first, then the peer's, count 2, mask 3) and `resetNodes = 2`. Re-written if the game clears it. |
| Lobby and menu messages (PFWE MESSAGE) | Sees each console's 8-byte sends as pops from the head of its free list (`0x004AB268`) and links a node from the middle of the peer's free list into its channel-1 queue. Wakes a thread waiting in `pdi1394_wait_event` by setting the vblank timeout counter (`0x003532E4`) to 180. |
| PFIM / CheckStatRpc | Nothing to do: the stock IRX answers. |
| Race frames (PFIS) | Changes one immediate at four call sites (`0x0026E9FC`, `0x0026EA64`, `0x0026EABC`, `0x0026EB00`: `addiu t2,zero,0x3E0` to `0x7C`) so the IOP writes only the console's own slot of `g_linkRecv` (`0x0049ED40`), then copies each console's slot 0 into the peer's slot 1. |

## Safety

- The hub admits only two consoles that both report the exact identity and
  whose four PFIS call sites hold the original word. A console left with a
  modified call site is refused until it is restarted.
- Readiness only reads. Nothing is written until both message pools are
  initialised.
- The reply-size immediate is read before it is written, read back after, and
  restored when the race ends or the session stops. If restoration cannot be
  confirmed (for example the emulator was closed mid-race), the session is
  reported as unconfirmed and the hub stops pairing until the affected
  emulator is restarted.
- When one console leaves a race, frames keep flowing for up to
  `end_grace_seconds` (4 s) so the other console receives the END frame
  (command byte 0x80 at frame offset 0x7B).
- Status block and queue writes are game data the IOP would have written;
  they are not undone.

## Evidence and limitations

Linux sandbox, 2026-12-04, two stock PCSX2 2.9.129 instances and an
unmodified disc: both consoles reached course select and the race grid, with
about 320 menu messages each way, then raced at 50 to 72 mph with stable 1st
and 2nd positions. That run used the standalone prototype this engine is
ported from. Offline tests: `tests/test_gt3_pine_relay.py`.

Not yet qualified:

- The ported engine itself, live (only the prototype ran live).
- Full races to the results screen, and quitting from either side (the
  prototype's one-sided quit is addressed by the END grace period, untested).
- A rare message-queue race: about one run in five lost a message in the
  prototype. The engine keeps the prototype's tail repair and resend.
- Long races (no lockstep: each console sees the other's frame after the
  host's delay), Windows, LAN latency and more than two consoles.

The retired managed route (compiled adapter, `[PiNE.GT3]`, `--gt3`,
`--gt3-hub`) was removed; see the git history before the docs cleanup.
