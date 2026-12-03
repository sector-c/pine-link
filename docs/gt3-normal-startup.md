# GT3 multiplayer in normal PiNE.LINK

**Deprecated compatibility route:** opt-in, owner-managed, pause-gated **PINE-only native EE adapter**,
Linux stock PCSX2, GT3 USA v1.10 (PBPX-95503, CRC 8AA991B0).
**No replacement IRX, HostFS module or modified ISO.**

This is now part of the **ordinary** `python pine_link.py` startup
selection. The former standalone `--gt3-managed` entry point and the
experimental observed-session-key/refresh setting have been removed from
the active GT3 route. The DA09 IRX evidence remains in `research/` for
reverse-engineering comparisons, not application installation.

## Migration to native allocation

The fileless native-allocator approach in PR #81 is the intended replacement.
The host-side transition contract in `hub/gt3_native_startup.py` is offline-tested;
it does not install hooks or control the emulator. Normal startup still uses
this pause-gated compatibility implementation until the owned runtime is
connected and qualified. There is no silent fallback after a native startup
failure. Do not interpret this deprecation as removal of the currently working
compatibility route.

## Initial configuration (one time)

In the existing `pine_link.ini`, configure the following section:

```ini
[PiNE.GT3]
enabled = true
disposable = true
auto_start = true
pcsx2 = /absolute/path/to/pcsx2
iso = /absolute/path/to/original_GT3_USA_v1.10.iso
profile_1 = /absolute/path/to/private/PCSX2_A
profile_2 = /absolute/path/to/private/PCSX2_B
```

Each profile is an independent **disposable** PCSX2 data directory with
PINE enabled. Do not point this at your everyday PCSX2 profiles: on
shutdown or a fault, the owner must terminate the emulator processes
so the native EE hook cannot continue executing after host detachment.
More profiles (`profile_3` through `profile_8`) can be added
contiguously when supported by the protocol. Only two-console live
multiplayer has been qualified so far. Relative paths resolve against
the INI's directory.

Run PiNE.LINK normally:

```sh
python pine_link.py
```

If `enabled=false` (the default), the ordinary eight-slot hub starts
instead. Existing Cobra/card reader behavior is unchanged.

## Automatic owned startup (default when GT3 enabled)

Once `[PiNE.GT3]` is explicitly enabled and disposable ownership consent
is given, normal `python pine_link.py` starts **all configured, new
PCSX2 instances**. It then watches their private PINE endpoints for the
original GT3 USA v1.10 game identity, original initialized driver, stable
process/connection generation, and **two consecutive paused-VM samples**.

The only remaining action is to **pause each emulator with PCSX2's own
Pause command**, after the original GT3 driver has initialized and
**before** entering Arcade > i.LINK Battle. You do not need to type
`launch`, `stage`, or `connect`.

When *all* owned VMs pass these checks, PiNE.LINK stages the original
14-hook native EE adapter and automatically connects the fixed multiplayer
cohort. Look for:

```text
GT3 AUTOMATION ... state='connected'
```

**Then resume all emulators** and enter Arcade > i.LINK Battle > Compete.

Do **not** resume before PiNE.LINK reports the connected state. If
preflight, process identity, generation, native signatures, or timeout
checks fail, the automation refuses to retry and terminates its owned
disposable emulators. Restart fresh VMs; don't force attachment to an
already running guest.

PINE can *observe* pause state but cannot reliably issue the stock
PCSX2 Pause/Resume action. Automatic emulator suspension and unowned
hot-attachment are deliberately not implemented.

### Manual operation, when needed

Set `auto_start = false` under `[PiNE.GT3]`. The same native relay
remains available through the original `launch 1`, `launch 2`,
pause both guests, `stage 1`, `stage 2`, `connect 1 2`, and
resume workflow. Alternatively, at the hub prompt enter `auto start`
to begin the same owned automatic launch and pause-gated connection.
`auto status` and `auto cancel` are available. These are **not
separate connection engines**.

Use `status` or `race status` to inspect original PFIM/PFIS/PFWE
traffic. Exit with `quit` or `stop all` to dispose the owned
emulator processes safely. A new attempt requires fresh processes.

## Explicit command-line access

For operators who prefer not to edit the INI, the **same** engine is
available through:

```sh
python pine_link.py --gt3 --pcsx2 /path/to/pcsx2 \
  --iso /path/to/GT3.iso \
  --profiles /path/to/profileA /path/to/profileB \
  --disposable --auto-start
```

The existing `--gt3-hub` command is retained as a compatibility
alias to this same owner-managed engine, **not** a separate experimental
implementation. The older `--gt3-managed` route is removed.

## Remaining limits

This is a verified **no-replacement-IRX connection and in-race PFIS
transport**, not proof of race-results screens, Windows support,
save-state/reset recovery, hot-detach, or installation into independently
running/unknown PCSX2 instances. It deliberately requires the
operator-controlled paused pre-i.LINK boundary. No original game or
emulator binary is bundled.
