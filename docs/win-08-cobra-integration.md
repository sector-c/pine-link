# WIN-08 Cobra Windows integration — in progress

Baseline main: 8d14565e6aff40ae07293707ec8ef197a0595831 (WIN-07 merged).
No CI workflow added. Neither Windows backend is made writable. No emulator
or game binary modification, SRAM patch, dongle patch, or additional relay
engine is introduced.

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
two independent existing cabinet wrappers; generated-profile provisioning
of this nested layout is not yet implemented. The profile and launch changes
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

## Verification pending

    python -m unittest tests.test_win08_cobra_transport tests.test_win08_cobra_launch -v
    python -m unittest discover -v

These tests are authored, not yet executed against a complete branch checkout.
Native Windows execution, the Job Object-to-Cobra disposal adapter, and
explicit writable admission remain pending. TCP evidence collection cost
under the continuous relay must be measured, not assumed acceptable.

The existing read-only WIN-07 persistent hub can be used after correcting the
profile layout. It does not initialize or relay Cobra. Native qualification
must test EX and JP separately, reversed cabinet order, fresh and existing
SRAM, cooperative selection and sustained full-speed play, forced cabinet exit,
confirmed cleanup, fresh process generations, and repeated sessions while
retaining the hub and profile group. Unknown/mixed fingerprints, duplicate
roles, unowned peers and uncertain cleanup must remain rejected.

Do not mark WIN-08 complete or enable managed writable Windows Cobra until
the actual two-cabinet native qualification succeeds.
