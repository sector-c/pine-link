# DA02: simultaneous native GT3 STATUS on two independent stock PCSX2 processes

**2026-11-30, America/Phoenix.** Original Gran Turismo 3 USA v1.10, stock PCSX2 2.9.129 Linux, two separately launched **owned/disposable** VM processes and distinct PINE Unix sockets. Source checkpoint `10d489008d93ea2cb9f255cce3df94ac682d2f79`. No product or native PFWE code changes.

## Result: PASS for two physical native adapters + controlled STATUS, NOT multiplayer race/link qualification

| Measurement | Independent VM A | Independent VM B |
|---|---|---|
| Local PINE port | 7651 | 7652 |
| Stock PCSX2 PID | 21405 | 21415 |
| Native GT3 memalign block | 0x00A24140, 32 KiB | 0x00A24140, 32 KiB in separate address space |
| Temporary native bootstrap | 0x00FCF840, retired | 0x00FCF840, retired |
| PFWE adapter image | 3,952 bytes | 3,952 bytes |
| Generation | 2351035714 (0x8C21F542) | 2351035715 (0x8C21F543) |
| Native handler | 0x00A24490 | 0x00A24490 |
| Original game i.LINK Battle | Worker active | Worker active |
| Worker thread | 43 | 30 |
| STATUS callback | ACK ID 1, matching own generation | ACK ID 1, matching own generation |
| Native original-game STATUS block | Exact 76 bytes | Exact 76 bytes |
| Mailbox after callback | Idle, fault 0 | Idle, fault 0 |
| Post-hub independent PINE reconnect | Same running VM and process | Same running VM and process |

Both separately initialized GT3 guests used the earlier research-only native-reserved setup, with native `memalign(64,32768)`, original 14 hook commit, malloc restoration and `RTOK` bootstrap retirement. The controlled setup observed **zero EE CPU thread scheduling nanoseconds** during each initial suspended staging interval. Neither installation required a `.pnach`/F9 patch file or Cabinet Manager. F9 used for renderer switching only. As before, these tests require **owned disposable VM containment and debugger CPU-thread suspension**; they do not establish a supported stock PINE execution lease, JIT/IOP/reset atomicity, or permission for unattended attachment.

A single new `HubManager` discovered the two real running VMs and obtained two independent opt-in **observation leases** using audited `ResidentOffer` parameters, distinct process identities and generations. Both full native-resident collectors accepted the exact installed image, original hooks and native retirement. Two separate authentic i.LINK Battle guest workers were active simultaneously, with independent advancing heartbeat, handler, thread and native generation.

To test native delivery on both, the disposable harness generated **different synthetic two-member 76-byte STATUS payloads** using the unchanged `RpcBus.topology(j)`, published only into the already-running research resident **data mailboxes**, and registered a single host callback expectation per lease. **Both original GT3 guest implementations executed their native PFWE STATUS callbacks, returned generation-bound ACK 1, changed the original game-owned 76-byte native status to the exact corresponding data and retired their mailboxes.** The host ledger matched the expected ACKs for each distinct session. There was no new PINE executable-code write during publication. No callback was duplicated or replayed in this specific trial.

After the observer hub closed, *fresh independent* PINE clients saw both same running VMs with distinct generations and healthy ACK state. Neither emulator was shut down by the hub. Only later did the separate scratch harness send SIGINT to each of its **owned** emulator processes; both left the process table and logged native VM pause, EGL unload and host memory release. Its two owned Xvfb instances were subsequently terminated. Exact emulator exit status was not available because the scratch launch script had already exited; no forced emulator kill was needed. Cgroup OOM and OOM-kill counters remained zero.

**The distinction is essential:** real separate PCSX2 processes, native GT3 i.LINK workers, PFWE acknowledgements and original-game STATUS effects were demonstrated. **Actual original-game PFIS/PFWE peer frame transport, automatic forwarding between instances, race negotiation/progression, timing, physics/synchronization and multiplayer gameplay were not tested or established.** The payloads came from a synthetic host topology, not one GT3 peer's native outgoing game traffic. This is a controlled dual-native integration milestone, **not a completed working GT3 multiplayer link**.

## Reproduction, source consistency and test evidence

Evidence archive: `gt3-da02-two-native-status-evidence.zip` **SHA-256 `b733b9d4e0275d82715fe81a979bfebf53701f15ef48d3e00e0c8d180a431314`**, 20 entries, per-file SHA-256 manifest verified. Contains research scripts, both setup records, single-hub runtime/callback result, setup and native emulator logs, final i.LINK screenshots and focused test output. **No game ISO, BIOS, original ELF, savestate or emulator binary.**

Unchanged local product blobs matched the PR checkpoint:

- `hub/manager.py` `cbde32236f22fdfec91961e637640e5dffaa53bd`
- `hub/gt3_native_recovery.py` `4513c339211ab57b40bae9a31a2c4aa6185b4eb4`
- `hub/gt3_native_lifecycle.py` `aa19e6893757c9bba880ab8fa0ffde693ecd64ea`
- `research/gt3/native_lifecycle_evidence.py` `c1b5c7c95cd3b9eec80ec9b2dcea0e2504164a9b`
- `research/gt3/native_retirement_candidate.py` `a92e863a16bff0146ad455707a03c95eb76cb903`

Fresh focused `python -m unittest -q` for native retirement, native lifecycle collector, hub lease, recovery and callback retirement: **51 tests passed**, zero failures/errors. No fresh full suite was rerun: product and original PFWE code did not change.

## Deployment decision and next real link gate

**Keep PR #38 draft.** Production auto-installs, non-owning arbitrary guest executable writes and default callback publication remain disabled. This evidence clears simultaneous two-native-process STATUS operation without hijacking or terminating the emulators, but leaves a real multiplayer link to qualify. The next decisive gate is capture of original native **PFIS/PFWE outgoing peer traffic** from VM A, delivery to VM B through a bounded generation-scoped route (and reverse), and observed guest-side race negotiation/state on **both** independent consoles, including disconnect/reset and pending callback behavior. Do not infer safety of an unattended writable bootstrapping mechanism from this controlled owned trial.
