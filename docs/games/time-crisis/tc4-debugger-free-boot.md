# TC4 supervised debugger-free cold boot (research)

## Result

Two local disposable PCSX2x6 v0.2.22 Linux pairs were launched with normal `-batch`, **without** `-debugger`, using the original System 256 BIOS, Super256 manifest, independent original dongles, complementary JVS roles, and unchanged TC4LOAD. The normal `StartPaused=true` setting stopped the VMs before the ELF was loaded. Ordinary frame-advance requests (Keyboard/N in the test profile) advanced each VM through boot. In both trials both cabinets reached the first fully matching loaded-code/cold-context sample on request 10. This is a count of requests, not a guarantee of ten executed frames. Both remained paused; the original RPC code window and the three startup anchors matched, and the previously qualified cold-context words were zero. The 360-byte shim was installed into RAM, read back and the original games resumed using their normal pause controls. No modified executable or debugger was used.

The initial trial reused the previous installer after a supervised unloaded-to-loaded search. The second trial exercised the new `BootWindow` class and shared pinned installation stage. Both reached native link state 3 on both cabinets at roughly 20 seconds after resume. Trial 1 last sample: 21.060 s, sends [45,48], receives [46,45]. Trial 2 last sample: 21.140 s, sends [40,40], receives [39,39]. All linked samples showed error 0. The execution environment interrupted both trials, so there is no final orderly provider summary or claimed endurance completion. Both emulator processes were no longer running after the interruption. Original TC4LOAD SHA-256 remained `eae3aed7d74462857b7fe0338beed93979a47aa6d5f4dafa4f9c4ef4096d415c`. These samples demonstrate repeatable debugger-free startup, not cooperative gameplay or extended-duration reliability.

## Research integration contract

This is a supervised, owner-controlled startup technique, not an arbitrary paused VM or ordinary automatic hub admission. Use fresh local disposable profiles and private Unix sockets, no saved states, no reset, no other PINE client, and no concurrent GUI inputs. Configure `StartPaused=true` and the standard frame-advance/pause bindings; launch the original arcade manifest normally (no `-debugger`). The controlling launcher must exclusively own both VM lifetimes and pause/resume actions. The following shows the integration shape for an existing research launcher; `step_a`, `step_b`, and `resume_both` are launcher callbacks, not provided PINE operations. In the live trials those callbacks sent the normal N/Space inputs to the respective X11 windows.

```python
from research.tc4 import fileless_entry as f, paused_boot as boot
original = f.inspect_elf(original_path)
window = original[f.OFFSET:f.OFFSET + f.END - f.ENTRY]
shim = f.shim_bytes()
# clients are Pine(private_endpoint(...)); pids are the owned child PIDs.
windows = [boot.BootWindow(c, p, window) for c, p in zip(clients, pids)]
for w, step in zip(windows, (step_a, step_b)):
    w.advance_until_loaded(step, emit=print_step)
leases = boot.install_pair(windows, shim)
resume_both()
peers = f.await_running(clients, pids, leases, shim)
f.run(peers, 65, scope='supervised debugger-free RAM-only trial')
```

The launcher must destroy both disposable VMs and close clients on all exits, including exceptions. Do not retry writes, reattach, or resume after an uncertain installation. The boot observer pins the original PINE connection before observing unloaded code, bounds the number of step requests, rejects partially loaded code or initialized contexts, rechecks both cold windows before any write, and hands the original leases to the provider. A paused status or matching sample is **not** a certified EE PC, thread-state proof, JIT invalidation guarantee, or reset-epoch authentication. The controlled transition and repeatable results are empirical evidence, not proof of safe hot attachment or an unattended installation on all hardware. The external normal emulator controls remain necessary. No automatic Start.cmd integration, Windows or combat qualification. Do not enable this research path in the normal hub. The missing IOP network service is still modeled by the existing EE RPC shim.

## Tests

Run the explicit research test modules, including `research.tc4.test_paused_boot` and `research.tc4.test_fileless_entry`. All 81 focused tests passed with TC4LOAD_ELF set to the user-supplied original. The new nine tests exercise successful installation and rejection of stale loaded state, nonzero contexts, partial load, missed window, lease loss, incomplete pair and changed window. Focused tests used the exact current-main PINE client and TC4 decoder in the local reconstruction, with earlier platform dependencies; full current-main regressions were not run. The prior debugger-assisted method remains available.
