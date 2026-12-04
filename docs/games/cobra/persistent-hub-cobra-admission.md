# Cobra — explicit persistent hub admission

This experimental bridge uses PH-04B fingerprint arbitration and the existing
Cobra native continuous relay. It is not a new relay, guest adapter, emulator
patch, or automatic writable attachment. Cobra's protocol choices remain
observation-only for generic leases. Only the dedicated owned-Cobra path can
lease the selected matching two-cabinet cohort.

## CLI

On Linux, with stock PCSX2X6 and two independent, preconfigured disposable
cabinet roots containing `data/PCSX2x6/` and `games/` (one original .acgame per
root, separate SRAM/dongle, complementary PCB IDs, PINE enabled, StartPaused
disabled), run from the repository root:

```sh
python pine_link.py --cobra-managed --pcsx2 /path/to/pcsx2x6 \\
  --profiles /path/to/cabinet-A /path/to/cabinet-B \\
  --evidence cobra-managed-test --seconds 180 --confirm-disposable --hub
```

The one-shot frontend starts its own hub, uses private Unix sockets and
process handles, waits for matching EX/JP fingerprints, and then uses the
same admission coordinator as a long-running owner-thread application.
Evidence is stored under the new evidence root: emulator logs at the root
and relay/initialization/disposal traces in session/. Native roles determine
cabinet order, not the order of supplied paths. Do not pause, load states,
reset the VM or attach another PINE client. Any uncertain write ends the pair.
A forced emulator exit can produce a nonzero launcher status even after
successful bounded relay completion; inspect the disposal evidence.

## Owner-thread API

A trusted process launcher (not arbitrary PINE discovery) must create and
retain independent disposable process handles. Configure the persistent
HubManager with the usual registry provider, and call hub.tick() on its
owner thread. Construct CobraAdmission(hub), authorize each configured slot
with its owned process and explicitly_disposable=True, then arm two
authorized slots using a new private evidence path and bounded session
duration. The selected protocol must already be Cobra EX or JP.

Call admission.advance() after each hub.tick(). It waits for the entire
authorized running cohort to match the selected fingerprint and process
generation. It obtains pinned transport leases, rechecks the original
arcade_discovery.select_arcade_pair() detector and native complementary
roles, then starts a single existing ManagedDriver on the next tick.
Startup is bound to that revision and role order; the existing cold-start
and relay guards still apply. The guarded connection uses the hub's pinned
transport and checks process handles, Unix socket identity and connection
epoch; it cannot reconnect on a fault.

admission.snapshot() exposes per-slot state. admission.cancel() ends an
active cohort, as does the hub's cleanup-gated protocol reset. Cancellation
before admission leaves caller-owned unmodified VMs alone. After admission,
including before the first worker poll, both processes must exit and the
worker must quiesce before lease release. Failed cleanup quarantines the
pair and blocks protocol switching. The caller-owned hub stays running.
Never automatically rearm after a fault or selection generation change.

## Qualification

The integration branch ports only the required continuous relay and managed
worker files, adds the packet-header field to the existing fingerprint
profiles, and leaves GT3, the existing paused arcade observer/relay and
ordinary retail discovery unchanged. New synthetic tests use actual
HubManager leases and simulated process/transport/relay objects; the
existing continuous startup tests are also ported. A separate Linux test
runs two real child processes per revision serving read-only Unix PINE
metadata and fingerprint responses, exercises kernel peer credentials and
pinned leases, then confirms disposal. Native initialization and gameplay
are mocked for this transport test.

On 2026-11-28 the complete uploaded integration-branch snapshot at
3fc52fc (with the follow-up changes in this PR) passed all 482 offline
unittest cases under Linux/Python 3.13.5. Two inherited SS2 registry-count
assertions were updated for the fifth retail protocol (GT3). This is a
complete integration-branch regression, not latest main or live emulator
qualification.

The public `--hub` discovery command remains read-only by default. There
is no generic automatic writable admission, automatic spawning from
discovery, live hot-plug, same-process reset detection, Windows support,
or proof of repeated gameplay reentry. Real EX and JP managed cooperative
runs and mixed-title switching must be qualified before merging or
advertising production support.
