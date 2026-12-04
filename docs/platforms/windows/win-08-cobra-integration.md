# WIN-08 Cobra Windows integration — in progress

Baseline main: 8d14565e6aff40ae07293707ec8ef197a0595831 (WIN-07 merged).
No CI workflow added. Ordinary Windows and cohort discovery backends remain
observation-only. A separate explicitly confirmed Cobra-only qualification
backend exercises the existing relay on two owned jobs. No emulator or game
binary modification, SRAM patch, dongle patch, or additional relay engine
is introduced. Production managed Windows admission is not enabled.

## Source verification (archived PCSX2x6 0.2.22)

The private project archive contains pcsx2x6-0.2.22.tar.gz (SHA-256
0485682591a5463d2c0ad14a68588da988c6d29bb9c5c5ef0ad351762365d308),
the corresponding Windows build and symbols, and both NM00021 manifests.
The source is not added to PiNE.LINK.

- pcsx2/Pcsx2Config.cpp, EmuFolders::SetDataDirectory: CustomDataPath is
  combined with PCSX2x6; the inis directory is beneath that effective root.
  ShouldUsePortableMode checks BOTH portable.ini and portable.txt and
  portable mode takes precedence.
- pcsx2-qt/QtHost.cpp: -datapath, -batch and -nofullscreen are supported.
- pcsx2/PINE.cpp, PINEServer::Initialize: Windows listens on IPv4 loopback
  using the configured slot; Linux uses a private Unix socket.
- pcsx2/VMManager.cpp: the manifest-relative subdir contains ELF, media and
  SRAM; dongle/card resolve against the effective MemoryCards folder.
- pcsx2/DEV9/ACSRAM.h and ACSRAM.cpp: the buffer is 32 KiB. An absent SRAM
  loads a blank buffer; a short existing file is unsafe to treat as fresh.
  The read-error path clears LockSave before returning. Existing SRAM files
  are therefore preflighted for exact size rather than auto-repaired.
- pcsx2/DEV9/ACATA_IO_CHD.cpp opens CHD with CHD_OPEN_READ; effective
  writable-media behavior and safe sharing remain separate qualification gates.

## Candidate changes

The hub Cobra lease checks full process-generation and epoch evidence when
the transport backend advertises that interface. Observation-only backends,
unowned tokens, changed generations and lost pins remain rejected. Legacy
Linux retains its socket identity check. OwnedPair now accepts a platform
supervisor disposal callback while retaining confirmed-exit checks.

For NM00021, Windows launch preflight validates the nested effective
PCSX2x6 data root and independent game assets. It accepts missing SRAM or
an existing 32768-byte regular independent SRAM, never creates or changes
either. The slot-edit helper targets the effective INI, not a flat wrapper
INI. The existing persistent registration model can be exercised with
two independent existing cabinet wrappers. Generated-profile provisioning
also supports the nested layout; originals remain unchanged. The profile and launch changes
are source-derived; the exact executable and effective paths must still be
qualified at runtime.

Layout (one copy per independent cabinet, not per session):

    group/Left/PCSX2x6/inis/PCSX2.ini
    group/Left/PCSX2x6/memcards/<dongle>
    group/Left/games/NM00021.acgame
    group/Left/games/NM00021/boot.elf
    group/Left/games/NM00021/<media>.chd
    group/Left/games/NM00021/sram.bin  (optional initially)
    group/Right/...                   (independent equivalent)

Do not migrate or overwrite existing profiles automatically. Existing flat
NM00021 cabinet registrations must be reviewed before use with this
source-specific layout.

## Shared lifecycle integration

The Windows supervisor now supplies generation-bound cabinet handles and
a pair-disposal callback to the existing CobraAdmission and ManagedDriver.
Both jobs are attempted even if one fails; exit codes are captured before
native handles are released. Unconfirmed disposal blocks further admission,
stale handles cannot dispose replacement jobs, and profile locks remain
held while fresh jobs are launched. The ordinary backends stay read-only.

## Regression results

Linux, Python 3.13 (uploaded branch snapshot plus verified changed source
files): 773 tests collected, 759 passed, 14 native Windows tests skipped,
zero failures. All 27 WIN-08 tests passed. Synthetic full-generation tests
exercise the real HubManager and CobraAdmission, mock startup/relay, both
revision selections, reversed native role order, repeated same-hub sessions,
mixed revision rejection, stale and uncertain job disposal, nested profile
provisioning and read-only command filtering. They are not gameplay tests.

    python -m unittest tests.test_win08_cobra_transport tests.test_win08_cobra_launch tests.test_win08_cobra_jobs tests.test_win08_cobra_qualification -v
    python -m unittest discover -v

## Native qualification (Windows, experimental branch)

First prepare or register a persistent independent two-cabinet group using
the WIN-06 instructions, with the nested Cobra data roots shown above. Use
the matching stock PCSX2x6 release, the same EX or JP revision on both
cabinets, distinct PINE slots, and complementary native cabinet IDs. Configure
native IDs/calibration using the emulator/game; no automatic SRAM editing
or game patches are performed. Do not run other PINE clients concurrently.

Default qualification launches the registered group, validates the pinned
owned TCP peers, detects the exact loaded fingerprint and cabinet order, and
runs the existing cold-readiness observer in check-only mode. It closes the
jobs and retains cabinet data. Use a new evidence directory outside the group
on each invocation. Example (PowerShell, repository root):

    python tools/win08_cobra_qualify.py --parent "C:/PiNE/Cabinets" --name cobra-pair --evidence "C:/PiNE/Evidence/cobra-readiness"

Inspect readiness.json and verify revision, distinct process identities,
native order and cold readiness. The parent of the evidence directory must
already exist. This stage sends no PINE writes; normal emulator execution
may still update its private data.

Only after that succeeds, explicitly opt into the bounded experimental
relay test (fresh processes, same persistent profiles):

    python tools/win08_cobra_qualify.py --parent "C:/PiNE/Cabinets" --name cobra-pair --evidence "C:/PiNE/Evidence/cobra-relay" --relay --confirm-experimental-relay --seconds 180

The confirmation is operator attestation, not a proof of a previous
readiness report. This command uses the exact existing Cobra startup and
continuous relay via the shared HubManager; it is not production admission.
Use --sessions 2 to test two normal sessions on one hub with fresh processes
between them. Faults stop the run without automatic retry. Ctrl+C stops the
owned group. A completed relay timer is not proof of cooperative gameplay.
Collect the console output and the entire new evidence directory, and
record Windows, Python and PCSX2x6 versions, actual gameplay/FPS, cooperative
selection and any observed desynchronization. Use separate EX and JP groups.

## Outstanding native gates

- Native regression, private profile effective paths and Windows PINE
  ownership evidence/connection performance under the continuous relay.
- Fresh and existing SRAM startup on both EX and JP, complementary native
  role setup, cooperative game selection, sustained full-speed play.
- Forced cabinet exit, confirmed cleanup, restart with fresh process
  generations and repeated sessions; actual console close handling.
- Production Windows managed Cobra admission remains disabled until these
  gates pass. Do not treat the experimental qualification command as
  production support or claim the WIN-08 completion criteria are met.
