# PH-02 — Automatic local endpoint discovery

The opt-in persistent hub now monitors up to eight configured local PINE slots, with no requirement that an emulator be present at startup. It is still read-only discovery, not a game relay.

## Run and configure

```sh
python pine_link.py --hub
python pine_link.py --hub --check-config
python pine_link.py --hub 28011 28012 28013
```

The bundled [PiNE.HUB] section of pine_link.ini defaults to localhost TCP ports 28011 through 28018. Blank node_N entries disable that slot; omitted entries retain their defaults. Explicit positional endpoints replace the configured list. `--config`, `--protocol-dir`, `--scan-interval`, `--retry-initial` and `--retry-max` override hub settings. `--check-config` opens no PINE connections. The ordinary CLI, fixed GT3 launcher and LAN behavior are unchanged.

Linux PCSX2 usually exposes Unix sockets, so configure actual paths or one dedicated socket directory per emulator:

```ini
[PiNE.HUB]
node_1 = unix-dir:/path/to/profile-A/runtime
node_2 = unix-dir:/path/to/profile-B/runtime
node_3 =
node_4 =
node_5 =
node_6 =
node_7 =
node_8 =
scan_interval = 0.5
retry_initial = 1
retry_max = 8
protocol_dir = protocols
```

The directory must be the actual runtime directory in which PCSX2 creates its socket; it is not necessarily the data-directory root. Only immediate actual sockets named pcsx2.sock* are candidates. Missing directories or sockets are offline, multiple candidates are rejected as ambiguous, and symlink candidates and regular files are ignored. Set explicit socket paths if multiple instances share a directory. Paths in the INI resolve relative to that INI; CLI paths resolve relative to the current directory. No recursive filesystem or network scan is performed. Numeric endpoints connect only to localhost through the existing PINE client. Keep PINE private and stop other PINE clients.

## Behavior

- Per-slot failed discovery backoff defaults to 1, 2, 4, 8 seconds and resets after success. Connected idle slots are polled each scan (default 0.5 seconds). Actual wall-clock polling also depends on sequential IPC timeouts.
- Canonical paths, normalized TCP ports and Unix socket device/inode identities prevent duplicate aliases, including aliases of leased endpoints. This is not proof of emulator process identity across distinct TCP ports or socket recreation races.
- Exact PINE serial/CRC/version is matched to the existing registry on each scan. Recognized, unmatched and managed-only states are metadata, not admission. GT3 remains managed-only; no arcade fingerprints or other engine-specific safety checks are performed by this layer.
- Offline, changed identity, socket replacement, match changes and configuration issues emit bounded events. Active leases retain exclusive ownership; no probe, rebinding or protocol change while leased.
- PINE metadata cannot prove process ownership or detect every same-revision reboot. PH-03 must qualify process identity/generations before writable automatic admission. No dynamic race membership is claimed.

## Verification, 2026-11-28

15 focused tests passed locally on Python 3.13.5 (7 PH-01, 8 PH-02). They cover default/configured slots, CLI overrides, invalid config, legacy parsing, all eight distinct simulated endpoints, independent capped backoff, registry changes and exact revision matching, real local TCP and Unix metadata stubs, Unix alias/ambiguity rejection, replacement and session lease isolation. The local source snapshot used the exact main PINE client, protocol registry, GT3 and TC3 profiles, and existing LAN settings module; this was not a complete main checkout or full regression/CI result.

Live discovery-only smoke test: stock Linux PCSX2 2.9.129 booted the original GT3 USA 1.10 ISO in a disposable profile with a private runtime directory. A hub started first with zero emulators, found pcsx2.sock.28112, read the exact PBPX-95503 / 8AA991B0 / 1.10 identity, matched polyphony.gt3.usa.1.10 as managed-only, and returned to offline after process termination without closing the hub. The VM needed forced termination (exit -9); this does not qualify graceful emulator shutdown. No guest memory writes, adapter installation, multiplayer race, eight-emulator live run or Windows live test was attempted.

Next: PH-03 node lifecycle and stable process identity. Do not enable automatic guest modification based on discovery alone.
