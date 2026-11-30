# Combined Windows qualification: Cobra EX/JP and GT3 (draft)

This research branch is built on top of **PR #32**, which already contains
**PR #31**. It adds only the Cobra EX phase-89 integration that is missing
from those branches, based on **PR #27**. It does not merge the older PR #27
branch wholesale or overwrite newer CBRLOAD-free Cobra code on `main`.

**Not yet qualified on native Windows. Do not merge into main or advertise
reliable Pair Play/racing based on synthetic tests alone.**

## Safety rules

- Use trusted, already prepared **private, disposable** profiles.
- Back up valuable game data separately. Never point two emulators at one
  writable profile or use a manually started process in an owned launch.
- Close other PINE clients before launch; never expose PINE TCP ports on LAN.
- Do not delete pending-run markers or defeat profile locks to bypass errors.
- Only original EX can use the experimental phase-89 flag; JP rejects it.
- GT3's guest-writing path is separate and must first pass the read-only
  GT3 qualification with the **same Windows emulator version and profiles**.
- No modifications to original games or original emulator installations
  are required by the copy-only Cobra preparation path.

## Cobra on Windows: test in this order

Prerequisite: independently prepared `pine_cabinets` created by
`cabinet_prepare.py` from two stopped PCSX2x6 profiles. The normal
preparation path reads the real EX/JP dongle in memory and does **not**
require a standalone CBRLOAD binary. See
`docs/cabinet-manager-preparation.md` for exact preparation commands.

1. Read-only Cobra readiness and process ownership:

   ```powershell
   python cabinet_launch.py --group "C:\PiNE\pine_cabinets" --confirm-experimental-launch
   ```

   Verify both owned PCSX2x6 launch, identify matching original EX or JP
   revisions, have complementary PCB roles, and shut down cleanly.

2. For **EX only**, after that readiness passes and with disposable files,
   explicitly attempt the original phase-89 guarded relay:

   ```powershell
   python cabinet_launch.py --group "C:\PiNE\pine_cabinets" --confirm-experimental-launch --relay --confirm-experimental-relay --experimental-ex-phase89-barrier --seconds 180
   ```

   Capture `pine_evidence_*`, record the two actual game screens, and
   confirm either Pair Play progress or the exact native failure. A passing
   relay worker is not by itself proof of actual cooperative gameplay.

3. For **JP**, omit `--experimental-ex-phase89-barrier` and use only the
   ordinary explicitly confirmed experimental relay after readiness.
   The EX-only phase-89 mechanism has not been verified for JP.

## GT3 Windows: separate independent qualification

Begin with the read-only command provided in
`docs/gt3-windows-preflight.md` (`--gt3-windows-preflight`).
The opt-in native write experiment (`--gt3-windows-experimental`) from
PR #32 remains **unqualified**. Its Clang/LLD, PINE ownership, paused
original GT3 USA 1.10 identity and durable cleanup-marker prerequisites
still apply. Having Cobra work does not authorize GT3 guest writes.

## Development verification versus production evidence

The maintainer-provided `main` ZIP at
`b96d64342e602ce3ac345d3a7fea4d3eaa5cd2e0` was exercised locally
with the **exact PR #27 Cobra runtime/policy modules and test fixtures**.
853 tests ran, 838 passed and 15 native Windows cases skipped.
The combined branch is a composition of that Cobra change with the
already draft PR #31/32 Windows GT3 code. Actual two-emulator native
Windows testing, including process cleanup, full Cobra EX Pair Play and
GT3 racing, remains mandatory.
