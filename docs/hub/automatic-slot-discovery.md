# Automatic sequential PINE slot discovery (SL01–SL05)

The ordinary `python pine_link.py` entry point now launches the eight-node
persistent hub. No per-game cabinet profile or launcher selection is needed
for initial detection. The PINE protocol, game protocol definitions and
engine-specific safety checks are unchanged.

## Commands

| Command | Candidates |
|---|---|
| `python pine_link.py` | 7651, 7652, ..., 7658 |
| `python pine_link.py --slot 28011` | 28011, 28012, ..., 28018 |
| `python pine_link.py --slots 7651 7654 7658` | exactly those three endpoints |
| `python pine_link.py --slots unix-dir:/tmp/vm1 unix-dir:/tmp/vm2` | two private Unix socket directories |
| `python pine_link.py --check-config` | print settings; no emulator connection |
| `python pine_link.py --legacy-pair` | old two-peer supervisor (28011, 28012) |
| `python pine_link.py 28011 28012` | old two-peer supervisor, explicit endpoints |
| `python pine_link.py --hub` | compatibility alias for automatic hub |

The `--slot` option accepts an integer in 1..65528 inclusive so an eight-slot
range never exceeds 65535. `--slots` accepts one to eight distinct, valid
local PINE endpoints; its order determines hub logical node ordering.
Invalid, duplicated or mixed conflicting choices fail before IPC starts.
Existing `[PiNE.HUB] node_N` entries remain an escape hatch for per-emulator
Unix socket paths, but need not be present in a normal installation.

## Process and protocol behavior

- Discovery continues while no emulator is running; holes in the list are fine.
- Only a matching exact revision, running VM and a recognized, legacy-auto-pair
  retail protocol can start automatic two-node memory relay.
- The hub leases its existing PiNE.SOL client connection to the original
  retail engine. The worker must quiesce before the endpoint can be released.
  Unconfirmed cleanup quarantines the affected nodes; failed guest writes
  are never replayed.
- The first two eligible nodes, ordered by their configured logical slots,
  become the pair. The game determines native player identities; PINE ports
  never directly assign arcade PCB roles.
- GT3 remains **managed-only** until native admission/membership checks are
  qualified for an automatic, unmanaged cohort. Discovery does not rewrite
  GT3 topology or silently launch emulators.
- Cobra EX/JP remains **observation-only by default**. `--cobra-auto` uses
  the existing separately qualified direct admission path, including all
  fingerprint and process checks. Not every supported game can be auto-linked.
- On Windows, unqualified TCP peers remain **read-only in the hub**; the
  explicit legacy pair command remains available for the previously supported
  two-endpoint engine behavior. Do not relax `observation_only` to shortcut
  missing Windows process-evidence qualification.

## Platform note

On Windows, a numeric PINE slot is a TCP port on localhost. On Linux,
`pine_sol.py` uses TCP only when the endpoint is numeric; original PCSX2
PINE may instead publish Unix domain sockets. Supply these with `--slots` or
configure `node_N = unix-dir:PATH` for one socket directory per emulator.
The hub does not probe unrelated IP addresses or forward PINE to the LAN.

## Regression qualification

Use `python -m unittest discover -s tests -p 'test_*.py' -q` for the full
synthetic and non-live suite. `tests/test_auto_slots.py` verifies slot
resolution, CLI validation, legacy fallback, sparse/disconnected members,
retail admission and managed-only/observation-only no-write restrictions.
Emulator live qualification remains independent of these unit tests.
