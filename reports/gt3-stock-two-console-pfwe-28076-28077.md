# GT3 USA v1.10: real native-game PFWE callback delivery on two stock PCSX2 consoles

Date 2026-11-28 UTC. **Disposable research evidence. Not a linked race or production protocol.**

## Setup

Two independent stock PCSX2 2.9.129 EE-recompiler instances, PINE 28076 and 28077, started from original unmodified GT3 USA v1.10 ISO, private BIOS and separate emulator profiles. Each console received a verified 32 KiB, 64-byte-aligned allocation in its own native GT3 heap using the experimental **paused host-managed Rep metadata transaction** (not a guest-native `memalign` call). The compiler-linked `native_adapter.S`, nine original-SIF-preserving pass-throughs and new `native_pfim_late_entry` were loaded in native-owned code storage. Only the **two original-game PFIM CallRpc** sites were redirected to the late entry; the other nine original-game driver SIF call sites remained original-SIF pass-through. No original callback-address or driver-init JAL redirection was used. Both guests resumed with the persistent PFIM host already attached.

The original GT3 consoles were navigated to Arcade Mode → I.LINK Battle. Both generated their own PFIM requests with actual guest send buffers and received acknowledgments; their native `native_worker` threads subsequently reported guest thread ID 21, correct magic `0x504c4e4b`, ready 1 and advancing heartbeats.

## Actual PFWE event delivery to GT3's native handler

A single host owner of each PINE connection published controlled PFWE events by writing selector, payload length and event bytes into the **guest-owned arena mailbox**, then writing event state=1 **last**. The native worker, not the host, was required to consume the event and clear the event state back to 0. Host never cleared event state.

Events were published and consumed independently by **both original GT3 guests**:

| PFWE selector | Payload | Guest A | Guest B |
|---|---|---|---|
| STATUS `0xffffffff` | 76-byte two-GUID topology with count=2/mask=3 | Published and consumed | Published and consumed |
| MESSAGE `0xfffffffc` | 12-byte source index=1, control=0x240, data=0 | Published and consumed | Published and consumed |

The **original GT3 native network state** (not a test marker) updated at `0x004AB238` to **node count 2** and `0x004AB23C` to **node mask 0x3** on BOTH consoles, following callback consumption. The host checked guest worker ready/magic/heartbeat before each publication, checked idle event mailbox and bounded the callback consumption to 15 seconds.

Representative live events:

```text
pfwe_event_consumed_by_native_worker 28076 STATUS node_count=2 node_mask=3
pfwe_event_consumed_by_native_worker 28077 STATUS node_count=2 node_mask=3
pfwe_event_consumed_by_native_worker 28076 MESSAGE node_count=2 node_mask=3
pfwe_event_consumed_by_native_worker 28077 MESSAGE node_count=2 node_mask=3
```

This is materially different from a synthetic callback unit test: real original GT3 EE guest code consumed the PFWE event and updated native game link state. It does **not** prove genuine PFWE source registration or actual physical IOP networking.

## Remaining gates

The experiment did not intercept original-game PFIS CallRpc/CheckStatRpc traffic or exchange the native 124-byte send frame / 992-byte receive buffers between consoles. It did not prove a synchronized connected menu, race, deterministic frame pacing or same-session native free. Adapter arenas must remain resident until the corresponding **disposable emulator process has fully terminated** because original SIF hook restoration does not prove all guest return addresses are clear. Guest code and media remained private. All claims are limited to the specific observed bounded local session.
