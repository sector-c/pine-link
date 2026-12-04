# GT3 independent native hub integration

This opt-in integration uses the **current**, Cabinet-Manager-free PiNE.LINK hub. It does not replace Cobra, card-reader, registry, legacy GT3 managed launcher or ordinary discovery. The original GT3 USA v1.10 remains `gt3-managed-v1` / `explicit-managed-only` in the protocol registry. No `--gt3-auto` flag is implemented.

## Available now

- `python pine_link.py --gt3-direct-observe --slots /private/pcsx2-a.sock /private/pcsx2-b.sock` on Linux runs eight-slot hub discovery plus read-only native prelink observation. For a bounded smoke test, append `--seconds 30`. It never installs, creates a gameplay session, or adopts emulator processes.
- `HubManager.observe_gt3_direct(endpoint, expected_token=...)` checks the current selected original GT3 revision, non-owning Unix peer, process/socket identity and exact discovery token, then borrows the hub's existing PINE connection for one read-only sample.
- `HubManager.start_gt3_native_monitor(endpoint, driver, expected_token=...)` accepts only `adapters.gt3.native_session.NativeLifecycleDriver`. The caller must explicitly supply a **trusted, separately audited read-only sampler** for an already-installed research resident, with `NativeSessionContinuity` bound to its original PID, process start tick, Unix socket inode, nonzero allocation generation and native handler. This method does not install or publish any callback.
- `adapters.gt3.recovery.NativeRecovery(hub, endpoints, sampler_factory=...)` is a research-only host coordinator. Its `ResidentOffer` is one-shot and binds the current `NodeToken`, host-audited generation, handler, arena and bootstrap addresses. It only offers **monitoring**, not installation or writable reattachment. No default CLI wires it in.
- Native observation sessions are barred from transfer into gameplay leases, including managed cohort resizing. An old native generation is never reaccepted within a running hub process, even after rediscovery or protocol reset.

The adapter's callback ledger records expected ACKs and explicitly abandons uncertain pending callbacks on a fault. **An observed ACK is not proof of original-game effects or exactly-once delivery; cancelling a host expectation cannot undo a callback already executing inside GT3.**

## Not included

There is **no native installer** on `main`, no automatic user-owned hot attach, no automatic native PFIM/PFIS publication, and no qualified Windows native session. The controlled PR #38 race ran with preinstalled guest code, owned disposable VMs and a debugger-supported EE execution boundary, not arbitrary unattended PINE hot patching. Stock PINE does not expose an authenticated reset/savestate epoch or guaranteed EE/JIT/IOP atomic install.

Five-minute original-game frame endurance previously passed on two Linux emulators, but the manually accelerated cars did not finish two laps. That remains a separate gameplay limitation, not a reason to enable arbitrary native writes.

## Tests

```sh
python -m unittest tests.test_gt3_direct_hub_integration tests.test_gt3_native_hub_integration -v
python -m unittest discover -q
python pine_link.py --gt3-direct-observe --check-config
```

Run from the project root. The direct observation CLI is Linux-only; its `--check-config` does not access an emulator. Preserve the existing `--gt3-managed` explicit testing path until an independent installer has completed its safety qualification.
