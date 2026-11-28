# GT3 USA 1.10: real native-owned PFIM RPC interception and completion

Research date: 2026-11-27/28 UTC. All trials used disposable stock PCSX2
Linux 2.9.129, the user's original unmodified GT3 USA v1.10 ISO and
private BIOS. The EE recompiler was enabled, compatibility patches off,
PINE restricted to a local Unix-domain socket. All proprietary material
and private executable/log artifacts were kept out of GitHub.

**What is now proven:** two original GT3 PFIM CallRpc sites can invoke the
relocated adapter **from the game's own 32 KiB native allocation**; a local
host publishes corresponding PFIM control completions; repeated real
synchronous and asynchronous calls advance successfully when a completed
NOWAIT control slot is retired by the guest.

**What is not proven:** actual two-console relay, PFIS game frames,
PFWE callback integration, full native driver setup, exclusive initial
bootstrap, JIT cache safety for arbitrary earlier compiled code,
same-session worker shutdown/free while 11 sites are active, or completed
multiplayer races.

## Actual game call arguments, not synthesized test arguments

The original game was entered through Arcade Mode and i.LINK Battle with
eleven native-owned **original-SIF-preserving** argument traces, one per
original audited GT3 1.10 driver call site. The source
research/gt3/guest/rpc_trace.inc.S records eight MIPS register arguments
for each hit, then jumps to the exact original SIF routine.

The original i.LINK traffic confirmed:

| Game call site | Native function | a0 client | a1 selector | a2 flags | a3 send pointer | a4 send length |
|---|---|---|---|---|---|---|
| 0x0026E8F0 | sceSifCallRpc | 0x004AB1A8 | 0x00000000 | 0 | 0x004AAF00 | 8 |
| 0x0026EBF0 | sceSifCallRpc | 0x004AB1A8 | 0x40000000 | 1 (NOWAIT) | 0 | 0 |
| 0x0026E8AC | sceSifCheckStatRpc | 0x004AB1A8 | other regs unspecified | | | |
| 0x0026EBB4 | sceSifCheckStatRpc | 0x004AB1A8 | other regs unspecified | | | |

For both real PFIM calls, the receive pointer, receive length, and
callback argument were all zero. This matches the existing adapter's
strict PFIM client and length/flag checks. The SIF client was the original
game object, not a synthetic one.

The built trace program occupied the GT3-native-owned allocation at
**0x0092B540**, with mailbox and tracing buffers inside the allocation.
The initial non-exclusively-owned 1 KiB staging buffer and temporary
malloc instruction had both been restored and readback-confirmed
**before** normal Arcade/i.LINK navigation. The native allocation itself
was not freed during any active original game call-site test.

## Real PFIM synchronous interception, PINE slot 28035

On a disposable stock game that had reached its original i.LINK entry,
the EE recompiler was paused. **Only the original 0x0026E8F0 CallRpc site**
was changed from its pass-through trace JAL to a JAL to the actual
native-owned adapter's rpc_call entry point. All other ten sites continued
forwarding original SIF.

On a subsequent original controller event, the real guest published
mailbox slot0:

- state = 1 (guest-owned pending)
- request_id = 1, selector = 0
- send length = 8, receive length = 0
- send payload = 0x00000240, 0x00000000
- reply_id = 0 before host publication.

The local host validated the header, wrote result = 0 first, then reply_id
= 1, and the real guest's synchronous adapter path **consumed the reply,
returned, and reset slot state to 0**. This is a complete real-game
synchronous CallRpc → native-owned adapter → local host → guest-completion
path, but not a real second-console data exchange. The VM was paused;
all 11/11 original GT3 SIF JALs were restored, verified again after
resuming, and the disposable emulator was terminated.

## Real PFIM NOWAIT failure exposed, PINE slot 28036

A fresh independent stock instance redirected original
**0x0026EBF0 CallRpc** and **0x0026EBB4 CheckStatRpc** to their
native-owned adapter entry points. After another real controller event,
the original game published a valid request:

- state = 1, request_id = 1
- selector = 0x40000000, send length = 0, receive length = 0,
  no guest receive pointer.

The host published a successful reply. Over the bounded subsequent
polling period, the guest **did not invoke CheckStatRpc in a way that
cleared this control slot**. Thus the original adapter remained in
state = 1 even after host completion. This made it unsafe to assume every
PFIM NOWAIT request would eventually be consumed through explicit game
polling, and would block later requests or cooperative worker shutdown.

All original instructions were restored and verified after resuming,
then the disposable emulator was terminated. No guest arena free occurred.

## Guest-side PFIM completion retirement fix

The opt-in GT3_COOPERATIVE_STOP assembly now has two narrowly scoped
additional behaviors, leaving the default legacy modified-core variant
unchanged:

1. A **new PFIM call** may retire a previous control slot only if the
   current state is 1, guest request ID matches host-published reply ID
   and the reply result is **zero**. The guest then resets state before
   issuing the new request. It cannot do this for pending, stale,
   poisoned, failed or mismatched requests. It also **cannot** do this
   for PFIS, which carries guest receive frames that must be consumed.
2. During a controlled worker stop (after an external producer
   quiescence boundary), the guest worker may similarly clear only a
   completed successful PFIM control slot before checking both RPC
   slots and callbacks idle. This worker-stop path is **compiled and
   structurally tested**, but has not yet been exercised against a real
   pending NOWAIT game call during live teardown.

No host writes the guest-owned state word. Host publication remains
payload/result first and reply ID last.

## Live repeated real-game PFIM sequence, PINE slot 28037

A third disposable stock GT3 recompiler instance used the modified
native-owned adapter at **0x0092B540**. Exactly **two original GT3 CallRpc
sites** (0x0026E8F0 and 0x0026EBF0) were redirected to the guest
adapter; the nine other audited sites retained original-SIF
pass-through behavior. Actual Arcade/i.LINK controller events and the
game's normal execution generated the following valid, host-acknowledged
mailbox requests:

| Guest request ID | Original GT3 PFIM selector | Length | Host reply |
|---:|---|---:|---|
| 1 | 0x00000000 | 8 | result 0, reply ID 1 |
| 2 | 0x40000000 | 0 | result 0, reply ID 2 |
| 3 | 0x00000000 | 8 | result 0, reply ID 3 |
| 4 | 0x40000000 | 0 | result 0, reply ID 4 |
| 5 | 0x00000000 | 8 | result 0, reply ID 5 |
| 6 | 0x40000000 | 0 | result 0, reply ID 6 |
| 7 | 0x00000000 | 8 | result 0, reply ID 7 |

In particular, request IDs 3, 5 and 7 followed acknowledged NOWAIT
controls that had no explicit CheckStat consumption. This demonstrates
**the corrected guest's completed-control retirement on actual GT3
call sites**, not just synthetic invocations.

When the bounded seven-reply proof finished, an **eighth NOWAIT request
was already pending** (slot state 1, ID 8, selector 0x40000000). The
test intentionally did not continue simulating the bus indefinitely.
The VM was paused and all 11 original SIF instructions restored and
readback-verified, then resumed and rechecked 11/11 originals. The
disposable VM was terminated with the in-flight allocation **not freed**.
This is not a qualified safe hot-uninstall at an active request boundary.

## Reproducible research components

- research/gt3/guest/native_adapter.S: guest-owned retirement of
  successful completed PFIM controls in optional cooperative-stop mode.
- research/gt3/guest/rpc_trace.inc.S and sif_trace.py: last-call register
  recorder and exact linked-machine-word verifier.
- research/gt3/real_pfim_control_host.py: a bounded host proof that only
  accepts those two observed PFIM request shapes, checks native allocation
  metadata and optional generation identity, writes result before reply
  ID, never guest slot state, and latches faults/no-replay. It is NOT a
  standalone adapter installer or two-peer relay.
- tests/test_gt3_real_pfim_control_host.py: simulated host safety/replay/
  stale-request tests; GitHub CI checks assembled worker stop/reuse paths.

The live experiments themselves used disposable private PINE/Xvfb
automation with explicit code restoration and VM termination; the
generalized bounded host component and its tests were committed after
the experiments, not substituted retroactively for their executed code.

**Next critical acceptance:** actual PFIS frame routing, PFWE callback
suppression/reinjection while original EE/i.LINK driver is active, full
quiescent hook restoration and guest native free during a single
running menu session, and two original GT3 consoles linked through
PiNE.LINK, then complete races. The initial unowned bootstrap remains
unqualified and needs a supported exclusive entry boundary.
