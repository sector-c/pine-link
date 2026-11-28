# GT3 experimental native adapter

**Current main status:** provisional managed-only Linux community support. See [the current tester guide](../../docs/gt3-experimental-testing.md) and [managed live race report](../../reports/gt3-managed-race-start-live.md). The historical checkpoints below describe earlier research restrictions; the separate schema-4 profile in the active registry is now explicitly managed-only, never automatic writable attachment.

Proof of concept for US Racing Pack PBPX-95503 / 8AA991B0 / 1.10 only. Read [live evidence](../../reports/gt3-us-110-poc.md) first. This directory is deliberately outside the active protocol registry. The normal PiNE.LINK command does not launch this engine.

Files: original assembly `guest/native_adapter.S`, linker script `guest/native.ld`, `native-patch-plan.json` (17 checked changes and original/core hashes), `gt3.u.110.protocol` (read-only original anchors), `mailbox_host.py` and `native_live.py`. Shared RPC state machine in `../../engines/ee_rpc_relay.py`.

Build the guest adapter with LLVM clang and lld (from repository root):

```sh
clang -target mipsel-none-elf -march=mips3 -mabi=32 -mno-abicalls -fno-pic -DMAILBOX_HI=0x004d -c research/gt3/guest/native_adapter.S -o /tmp/gt3-native.o
ld.lld -m elf32ltsmip -T research/gt3/guest/native.ld /tmp/gt3-native.o -o /tmp/native_adapter.elf
```

An equivalent **explicitly legacy** builder mode is available. It pins the
original fixed mailbox at 0x004D0000 and checks the known 880-byte code hash:

```sh
python research/gt3/build_guest.py --legacy-modified-core --base 0x004c0000 --size 0x8000 --output /tmp/native_adapter.elf
```

Do not pass only `--base 0x004c0000` to the dynamic builder: its mailbox
would be 0x004C1000 and the original patch plan expects 0x004D0000.
The legacy builder is **not a dynamic allocator or modified-ISO installer**.

The experimental unmodified-image research remains separate and disabled:

```sh
python research/gt3/build_guest.py --base 0x01801000 --size 0x8000 --output /tmp/gt3-dynamic.elf
python research/gt3/reloc_hooks.py /tmp/gt3-dynamic.elf
python -m research.gt3.live_hook_probe --seconds 60 /path/to/local/pcsx2.sock
```

The first two commands only produce offline guest bytes and proposed
game-specific hook words. The last command **reads only** verified original
instructions from a running US 1.10 stock guest. The optional
`--cooperative-stop` builder path is not a safe installer or remover.
See [the dynamic-install evidence and acceptance gates](DYNAMIC_INSTALL.md).
Neither native allocator ownership, EE instruction-cache synchronization nor
hot removal is qualified.

The tested ELF load segment at 0x004C0000 is 880 bytes (SHA-256 2959b1e56f1e78abf4b15dc76c3dd84d9e300b39491b14f5736041907f58a127). The experimental native run used the original bootstrap and a private modified CORE.GT3 container: verified original core SHA-256, changed the 17 words in the patch plan, included an additional load section at 0x004C0000 of 0x16000 bytes (original adapter text followed by zeroes), reserved the arena by shifting both heap starts, and rebuilt the container and its embedded consistency signature. The earlier local patch preparation was interactive and is not an automated installer in this commit. Do not overwrite original media or distribute modified game binaries. The committed sources and plan document the actual approach; an automated, verified installer remains a separate task.

For already prepared matching modified cores, boot stock PCSX2 Linux with separate profiles, enable PINE and use the actual distinct Unix sockets. From repository root:

```sh
python research/gt3/native_live.py --elf /tmp/native_adapter.elf --seconds 180 /path/a/pcsx2.sock /path/b/pcsx2.sock.28012
```

This standalone packaged launcher is adapted from the live test script; it has not itself undergone live qualification. It checks the guest identity, heap, worker magic, adapter bytes and patched words, and limits writes to the reserved mailbox. Do not run with Python -O; do not attach to unrelated games. Up to six local endpoints can be supplied, but only configurations in the live report are qualified. Start all consoles before entering i.LINK; choose Compete or Broadcast in the original menus. `--experimental-coalesce-keys` enables the four-console retry's pending duplicate key optimization, off by default. Stop all disposable VMs at the end of a bounded run; no hot restoration, disconnect recovery or save-state handling is promised. Do not expose PINE sockets remotely.

No proprietary game binaries, emulator or BIOS are included.


## Live native allocation proof (separate, disposable stock-PCSX2 experiment)

A **new reconstruction** has now executed through original GT3's own
\`memalign(64,32768)\`, run a tiny marker routine *from the allocated block*,
called the original native allocator free routine, and restored the original
single hook and temporary buffer. It was run on stock PCSX2 2.9.129 in
separate EE-interpreter profiles and in a standard EE-recompiler profile.
Read [the evidence and important limitations](../../reports/gt3-stock-native-alloc-live.md).

The exact old 4 KiB allocator bootstrap script is still missing. This new
experiment uses an **unowned, inactive 1 KiB driver frame buffer** as temporary
stage0 storage; it is not a production-safe, hot-uninstallable integration.
Do not run it on an existing save or online session. No BIOS, ISO, adapter
binary or emulator executable is distributed.

Build the independent one-shot research bootstrap offline:

\`\`\`sh
clang -target mipsel-none-elf -march=mips3 -mabi=32 -mno-abicalls -fno-pic \
  -c research/gt3/guest/native_alloc_probe.S -o /tmp/gt3-alloc-probe.o
ld.lld -m elf32ltsmip -T research/gt3/guest/native_alloc_probe.ld \
  /tmp/gt3-alloc-probe.o -o /tmp/gt3-alloc-probe.elf
\`\`\`

For a **disposable** fresh stock GT3 USA v1.10 VM in PCSX2 Linux with
compatibility patches disabled and local Unix-domain PINE enabled, use
the read-only preflight before invoking a live-write experiment. The
probe must attach during an early boot window when native \`malloc\` is
still being called. You must explicitly accept the temporary guest writes:

\`\`\`sh
python -m research.gt3.live_hook_probe --seconds 60 /private/runtime/pcsx2.sock
python -m research.gt3.live_native_alloc \
  --socket /private/runtime/pcsx2.sock \
  --elf /tmp/gt3-alloc-probe.elf \
  --iso /private/original-gt3-usa-v1.10.iso \
  --allow-disposable-writes
\`\`\`

The preflight and the live-write experiment are separate operations.
The runner verifies original-code signatures, native heap metadata,
the empty/stable temporary buffer and a single original instruction
before patching it; it restricts the write region and verifies restoration.
The experiment may fail if the game has passed the malloc call window.
If PINE or a cleanup readback fails, **terminate the disposable VM**
rather than trying to reconnect or continuing gameplay.

This tests the native 32 KiB heap allocation/execution/free contract,
**not** the full GT3 RPC adapter, worker shutdown, reversible i.LINK
integration or JIT coherency for already-compiled code.


## Relocated adapter and worker lifecycle live qualification

The controlled **native-owned relocatable adapter** test now passes in both
stock PCSX2 2.9.129 EE interpreter and recompiler modes. Read the
[live evidence, including limitations](../../reports/gt3-stock-native-adapter-lifecycle-live.md).
This is still a **disposable research proof**, not enabled GT3 multiplayer.

The test differs from the earlier 7-instruction marker: it places the actual
`native_adapter.S` code in GT3's own 32 KiB allocation, calls the real
`rpc_call`, `rpc_check`, and `callback_pump` entry points with controlled
PFIM/PFIS/PFWE messages, starts the adapter's worker on an allocated stack,
and requests cooperative stop. A separate EE guest harness checks
`THS_DORMANT`, deletes the worker, verifies its disappearance, and permits
native free only after the temporary hook is restored. The temporary staging
buffer is restored after the guest-side free-list transition is recorded.

Research sources are `guest/adapter_lifecycle_stage.S` and
`guest/adapter_lifecycle_probe.inc.S`. The harness is appended to the
original adapter **only for the disposable test**, starting at guest
allocation +0x800; the normal adapter is unchanged in production.
CI builds that composition offline at two distinct addresses, checks
deterministic output, and does not execute guest writes.

There are **four separate unresolved production gates**: exclusive and safe
bootstrap storage; verified installation and restoration of all 11 original
i.LINK RPC call sites with JIT/cache synchronization; real native PFWE
callback integration and host request timing; and repeatable two-console
activation, gameplay, shutdown, and reentry during ordinary menu activity.
None of these is implied by synthetic RPC ABI success. Keep all game images,
BIOS files, emulator binaries, private logs, and compiled proprietary
artifacts out of source control.


## Real-game 11-site SIF pass-through research

The next stage has tested **all eleven original i.LINK driver call-site
JAL replacements on running stock GT3** without changing the ISO or
global SIF implementations. The landings are in a GT3-native 32 KiB
allocation and **tail-jump to the exact original SIF functions** after
counting calls. The temporary unowned bootstrap and its original
instruction were restored **before entering the actual game menu**.

Both EE interpreter and recompiler trials observed four genuine GT3
i.LINK Battle call sites. The original SIF client pointers were populated
in the recompiler trial. The other seven hooks were installed and
restored but not reached in this limited menu observation. All eleven
original instructions were restored/read-verified under paused VM
status; the native observer arena was *not* freed during a running game.

See [the detailed stock-game report](../../reports/gt3-stock-native-sif-hook-live.md)
and the research-only components:

- guest/rpc_passthrough.inc.S: eleven original-SIF-preserving landings.
- sif_passthrough.py: actual ELF machine-word and original-target audit.
- paused_sif_transaction.py: explicit, fail-closed paused-VM hook guard
  with 32 KiB native Rep ownership, exact code and original instruction
  checks. It never pauses/resumes the VM itself or authorizes free.
- tests/test_gt3_sif_passthrough.py and tests/test_gt3_paused_sif_transaction.py:
  offline relocation, mutation, partial-PINE-write and recovery checks.

The live experiments used private disposable harness scripts. Running
sif_passthrough.py alone is **dry-run only** and never connects to PINE.
The independent paused transaction module does not manufacture a
native allocation, prove JIT cache synchronization, or establish
an exclusively owned initial bootstrap. Do not install these hooks on a
normal profile or attempt a free during an active guest SIF path.

Actual PFIM/PFIS **redirection**, PFWE server integration, safe
same-session hot unload and linked multiplayer are **not yet achieved**.


## Real PFIM bridge hardening, and the remaining exclusive bootstrap blocker

The real GT3 i.LINK menu has now used the relocated adapter to acknowledge
**seven consecutive original PFIM controls** via PINE while running under
the EE recompiler. This validated two actual game CallRpc sites and the
guest's completed-NOWAIT PFIM retirement. The private live trial ended
with another request pending, so **live native free was not attempted**.
Read [the original-game PFIM evidence](../../reports/gt3-stock-native-pfim-real-live.md).

For repeatable controlled research, `paused_pfim_bridge.py` now checks
the exact MIPS `rpc_call` prologue, full original-SIF pass-through
installation, native Rep ownership, paused state and empty mailboxes
before redirecting just the two qualified PFIM sites. It restores the
eleven originals only with all slots idle. It never assumes EE JIT cache
coherency or grants native free permission. Ten targeted synthetic
tests pass locally, and the actual linked guest ELF passed offline
machine-word verification. This is **not** a standalone installer or
newly demonstrated live-run use of the standardized wrapper.

The built-in PCSX2 debugger was tested as an alternative to borrowing
a temporary, unowned GT3 1 KiB frame buffer. An attempted paused-register
entry to the native allocator did not yield a verified allocation and
reversible CPU return. The result is documented as
[a failed exclusive-bootstrap experiment](../../reports/gt3-stock-debugger-allocator-negative.md).
Do not treat debugger availability as safe dynamic installation.

The remaining production gates are an exclusively owned first-stage entry,
real two-console PFIS/PFWE operation, reliable original i.LINK callback
integration, JIT-cache coherency for hook replacement/restoration, and
same-session hook/worker cleanup plus native free. The normal PiNE.LINK
protocol registry still excludes this game.


## Two simultaneous stock GT3 peers: resident PFIM controls

The latest disposable original-GT3 research reached **two simultaneously
running stock PCSX2 2.9.129 EE-recompiler consoles**. Both independently
entered Arcade Mode → I.LINK Battle with the same guest EE arena address
in separate emulator address spaces. The native host-managed heap
reservation avoided the old temporary borrowed executable staging
buffer. The new single-writer \`persistent_pfim_host.py\` remained attached
while each original game generated **six genuine PFIM controls** with
request IDs 1..6, and all **12 replies** were published successfully.
Neither guest's PFIM mailbox was poisoned; the host never cleared
guest-owned slot state. An earlier fixed-duration host had timed out
before the guest's next PFIM call, so this corrects a real responder
lifetime failure. Read the [two-console PFIM evidence](../../reports/gt3-stock-two-console-resident-pfim-28060-28061.md).

**This is not two-player multiplayer**. Only two original-game PFIM
CallRpc sites use the adapter; nine other driver sites still preserve
original SIF, so no real PFIS frame exchange or PFWE callback network
transport is connected. Native memory is reclaimed by terminating the
two disposable VMs, not by a safe hot-free routine. Never stop the
resident host while either hooked guest can still issue requests.

A separate research-only \`full_driver_plan.py\` now derives all **14**
required original EE instruction changes for a future complete
driver: seven CallRpc, four CheckStatRpc, two PFWE callback-address
words and one original driver-bind JAL. \`full_resident_host.py\` uses
the existing \`RpcBus\` and mailbox code to model the full PFIM/PFIS/PFWE
host with strict early-worker and fail-closed behavior, **but no
full original-game PFIS/PFWE live test has passed**.

Two additional disposable live pairs tested the extra callback and
binding hooks. Both failed to reach I.LINK Battle in their bounded
software-rendered intro/menu windows; the native worker's ready and
heartbeat markers remained zero. This means worker entry is
**unexercised, not established**. Read the
[worker-entry negative trials](../../reports/gt3-stock-worker-entry-28062-28065.md).

GT3 remains excluded from the production protocol registry until real
PFIS/PFWE traffic, worker startup, safe EE JIT instruction transitions,
menu quiescence and same-session native release or a justified
lifetime-resident memory policy are validated. No game image, BIOS or
emulator binary was committed.


## Live native PFWE delivery and two-node GT3 topology

With the original game running in **two stock EE-recompiler PCSX2
processes**, the tested \`native_pfim_late_entry\` now starts the
native callback worker on the first genuine PFIM control. The
guest's own PFWE callback pump consumed host-published STATUS
(\`0xFFFFFFFF\`, 76 bytes) and MESSAGE (\`0xFFFFFFFC\`, 12 bytes)
on **both** consoles, clearing the event state itself. In the
original game network state, each console reported **two nodes**
and **mask \`0x3\`**. No modified game ISO was required.
See [the bounded PFWE live report](../../reports/gt3-stock-two-console-pfwe-28076-28077.md).

This is **real callback execution and topology handling**, but the
events were supplied for a controlled experiment. It is not yet
normal i.LINK networking or racing. The original game PFIS frame
transport (124-byte sends, 992-byte replies) and a full peer relay
still need live verification.

\`disposable_supervisor.py\` enforces a per-process-lifetime memory
policy for research sessions: all instrumented PCSX2 processes
must have exited before detaching the host, and the 32 KiB guest
code allocation is **never hot-freed** based on PINE readback alone.
This sidesteps an unproven runtime free, rather than claiming to
have solved JIT return-address quiescence.
