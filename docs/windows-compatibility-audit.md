# WIN-01 — Windows compatibility audit and baseline

Status: **source audit available; native Windows qualification OPEN.** This is not a Windows support release. WIN-02 can proceed against the requirements below.

## Baseline and scope

Audited PiNE.LINK at 07c33e62a228eda67a02741670a183d864fd687d; this documentation is being integrated on top of e175fe1cd6fbb65fb7324aded1f48d28bd7347ce. The source audit is not exhaustive for historical research tools. No runtime engine, admission policy, or Linux launcher is changed by WIN-01.

## Source findings

| Area | Finding | Required follow-up |
| --- | --- | --- |
| pine_sol.py | Numeric endpoints already use IPv4 loopback TCP; synchronized persistent exchanges, connection epochs and pinning exist. Unix peer PID is Linux-specific. | Preserve transport semantics; Windows ownership evidence must not be inferred from a port alone. |
| hub/node.py | Linux /proc boot ID and start ticks establish process identity. | Platform-neutral identity contract, PID reuse protection. |
| hub/cli.py | select() on stdin is not portable to Windows console handles. | Windows console and redirected input qualification. |
| research/cobra_managed.py | Linux guard, flock, XDG paths, private Unix sockets, socket peer credentials, owned process disposal. | Isolate native platform operations without weakening ownership, profile or cleanup checks. |
| hub/gt3_cli.py and research/gt3/managed_cli.py | Linux guards, private runtime directories, subprocess session handling. | Shared launcher backend; retain fresh-cohort and disposal contracts. |
| research/gt3/native_live.py | Historical Unix-only modified-core proof of concept. | Not a prerequisite for stock Windows support; audit separately. |
| tests/test_hub_lifecycle.py | Linux credential tests are explicitly platform-gated. | Equivalent Windows regression cases. |

Source references: [PiNE.LINK audit revision](https://github.com/sector-c/pine-link/tree/07c33e62a228eda67a02741670a183d864fd687d), [PCSX2 upstream](https://github.com/PCSX2/pcsx2), [PCSX2X6 v0.2.22 PINE](https://github.com/PS2Homebrew-arcade/pcsx2x6/blob/v0.2.22/pcsx2/PINE.cpp), [PCSX2X6 Qt launcher](https://github.com/PS2Homebrew-arcade/pcsx2x6/blob/v0.2.22/pcsx2-qt/QtHost.cpp).

Windows PINE uses localhost TCP in the reviewed upstream implementations. The PCSX2X6 tag explicitly binds INADDR_LOOPBACK and supports -datapath and -portable; -portable overrides -datapath. Prefer distinct explicit data paths and verify the effective paths on each build. Do not expose PINE to a network. Distinct ports are necessary but not proof of distinct VMs, ownership or independent persistent state.

## Proposed qualification targets

Windows 10 22H2 x64 (legacy compatibility target, not an OS security-support recommendation) and supported Windows 11 x64 releases; CPython 3.10 minimum, 3.12 regression baseline; stock PCSX2 2.9.129 and PCSX2X6 v0.2.22 as initial reference builds, with exact binaries/hashes recorded. No WSL, custom emulator patches or administrator privileges should be needed for ordinary use. Any required emulator runtime dependencies are separate.

WIN-02 must preserve fail-closed ownership and generation checks, explicit authorization, no automatic writable admission, no write replay, verified disposal and profile isolation. Windows native process handles, process creation identity, TCP ownership information and native locking are candidate platform mechanisms, not qualified implementations. Shared fingerprinting, protocols and game engines remain unchanged.

## Native qualification procedure

Use separately configured disposable profiles and legally obtained local game assets. Do not use production saves; for Cobra, use independently initialized SRAM and record language/region and PCB role rather than assuming packaged SRAM defaults. Record OS build, architecture, Python version, repository SHA, emulator release and executable hashes, effective data directories, actual PINE settings and game metadata. Close other PINE clients.

1. Launch two stock PCSX2 instances with separate data directories, PINE enabled and distinct slots (e.g. 28011 and 28012). Boot both games. From the PiNE.LINK root run:
   `python tools/win01_probe.py --repo . --ports 28011 28012 --samples 300`
2. Repeat with 3600 samples and save JSON using PowerShell redirection:
   `python tools/win01_probe.py --repo . --ports 28011 28012 --samples 3600 > win01-pcsx2.json`
3. Repeat with two PCSX2X6 instances, then a mixed PCSX2/PCSX2X6 pair. Record exact launch arguments and config paths. The probe uses metadata only; it does not attach a relay, write guest memory, establish process ownership or prove gameplay.
4. Verify portable mode separately and explicit data path isolation: independently change a harmless setting, restart, and confirm the other profile is unchanged. Verify independent mutable SRAM/cards/config/logs as applicable. Test game arguments, paths with spaces, conflicting portable settings, and failed launch.
5. Repeat with an occupied port, stopped VM, and restart during sampling. A pinned connection must fail rather than reconnect; a fresh run may discover a new connection. Record negative results. Verify ownership, locking, cleanup and reset separately as WIN-02 and later workstreams implement them.
6. Run `python pine_link.py --list-protocols` and `python -m unittest discover -v` on Linux and native Windows. Existing .github/workflows/ss2-qualification.yml already targets Ubuntu and Windows with Python 3.12; CI is not proof of emulator runtime qualification.

## Acceptance ledger

| Task | Status |
| --- | --- |
| WIN-01.1 Linux dependencies | Principal paths audited; historical utility inventory incomplete |
| WIN-01.2 PCSX2 Windows transport | Source evidence; native pending |
| WIN-01.3 PCSX2X6 Windows transport | Tagged source evidence; native pending |
| WIN-01.4 simultaneous instances | Native pending |
| WIN-01.5 independent profiles | Source capability; effective isolation pending |
| WIN-01.6 CLI launches and overrides | Source capability; native pending |
| WIN-01.7 OS/Python targets | Proposed baseline defined; native pending |
| WIN-01.8 regression environment | Existing CI definition and read-only probe; current CI and native results pending |

Completion gate: retain reproducible logs demonstrating simultaneous persistent communication with multiple unmodified Windows emulator instances and the associated profile/launch/OS checks. A successful synthetic or Linux test does not close this gate. Probe local compilation and three synthetic checks (stable, identity drift, expected mismatch) passed; full suite and real Windows were not run as part of this change.
