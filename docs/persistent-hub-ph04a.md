# PH-04A — Automatic protocol arbitration

This phase adds metadata-only game selection to the opt-in persistent hub. It does not attach or modify a guest, create a native race session, or replace the existing fixed managed GT3 launcher. The hub does not require a game selector.

## User behavior

Run `python pine_link.py --hub` with configured local endpoints. The first scan containing an eligible exact serial/CRC/revision match selects that protocol; if several appear in the same scan, the lowest logical slot wins. Running and paused VMs are candidates. GT3 managed-only profiles can select the intended protocol but still require explicit managed admission. Unregistered revisions and unidentified arcade profiles cannot select it; Cobra requires a later fingerprint-aware integration.

Selection remains locked while an observed node reports that exact identity or any session lease is active. Other recognized games remain visible as different-game and cannot be leased by a driver. Total leased nodes cannot exceed the selected profile's declared capacity. Loss of the registry entry while the original identity remains visible does not switch the lock or allow new leases. Drivers still own engine-specific compatibility, identity and write checks.

After all matching observations disappear and all leases have been safely cleaned up, the default five-second grace starts; reconnection cancels it. At expiration the old lock is released and another eligible game can be selected. Grace is configured as `protocol_grace = 5` under [PiNE.HUB] or with `--protocol-grace`; zero means immediate release. It measures observed disappearance, not necessarily a physical emulator shutdown. Sequential IPC and retry timing can delay discovery.

In an interactive console, press R (then Enter on POSIX; reset plus Enter also works on POSIX). The owner thread ends all leases using the existing cleanup contract before clearing selection. The previous game is held out until it disappears, a different game is selected, or the user resets a second time while no game is selected. This makes switching possible even if the original game stays running. Reset does not directly reset emulator processes; existing driver cleanup may terminate its explicitly owned disposable VMs. A cleanup failure quarantines every affected endpoint and blocks protocol switches/new leases for this hub lifetime. Keep the hub running for diagnostics and recover the affected emulator processes before restarting it; no unsafe force-release option.

## GUI-independent interface

- `hub.protocol_snapshot()` returns immutable selection metadata, generation, suppressed identity, empty-since time and blocked status. Generation changes on selection, release and successful reset.
- Endpoint snapshots expose `protocol_relation` separately from the node lifecycle: selected, different-game, reset-held, profile-changed, unmatched, offline, quarantined or switch-blocked. Selected means a metadata match, not admission.
- `hub.request_protocol_reset()` can be called from a GUI thread. It coalesces requests and executes cleanup on the hub owner thread before the next session poll. `hub.reset_protocol()` is the owner-thread synchronous API. Events include protocol_selected, protocol_released, protocol_reset, protocol_reset_blocked, protocol_switch_blocked and node_protocol_relation.
- Existing explicit HubManager instances without a registry provider preserve their previous lease behavior. The public persistent hub provides the registry and enables arbitration. Legacy CLI behavior is unchanged.
- This locks exact identity, profile ID, engine and capacity, not an authenticated guest or complete profile-content fingerprint. Native lifecycle validation remains mandatory.

## Verification (2026-11-28)

Nine new tests passed, covering deterministic first selection, incompatible and transitional observations, retention/reconnect/grace release, queued manual reset with lease cleanup, old-game suppression and second reset, mixed-game and capacity rejection, failure quarantine/blocking, registry loss, active lease retention, and grace configuration. The reconstructed checkout passed 361 tests (352 prior plus nine); it is not a complete current-main checkout and lacks later main-only SS2/Cobra tests. Core registry and previous hub files match main before edits.

An additional POSIX pseudo-terminal smoke test ran the actual hub CLI module against two real localhost TCP metadata stubs (GT3 and TC3). The hub selected GT3, accepted R/Enter, selected TC3 while the GT3 stub remained connected, and exited normally after its bounded run. Each stub served 39 metadata exchanges, with no unexpected commands. This is a transport and terminal-control test, not live PCSX2 gameplay. Windows keyboard handling and live native mixed-title switching were not tested.

Next: PH-05, connecting selected-protocol eligibility to explicitly authorized GT3 adapter admission.
