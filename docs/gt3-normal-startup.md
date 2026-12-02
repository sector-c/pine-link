# GT3 multiplayer in normal PiNE.LINK

**Supported route:** opt-in, owner-managed, **PINE-only native EE adapter**,
Linux stock PCSX2, GT3 USA v1.10 (PBPX-95503, CRC 8AA991B0).
**No replacement IRX, HostFS module or modified ISO.**

This is now part of the **ordinary** `python pine_link.py` startup
selection. The former standalone `--gt3-managed` entry point and the
experimental observed-session-key/refresh setting have been removed from
the active GT3 route. The DA09 IRX evidence remains in `research/` for
reverse-engineering comparisons, not application installation.

## Initial configuration (one time)

In the existing `pine_link.ini`, configure the following section:

```ini
[PiNE.GT3]
enabled = true
disposable = true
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

## Console installation workflow

The GT3 hub starts idle and displays its operator commands. Type:

```text
launch 1
launch 2
```

Both stock emulators now boot the original disc image in **owned**
processes. Once the GT3 original IOP driver has initialized but
**before** entering Arcade > i.LINK Battle, pause **both emulators using
PCSX2 pause** (not the in-game pause menu). Keep them paused and type:

```text
stage 1
stage 2
connect 1 2
```

If any stage rejects a process, identity, memory signature or pause
boundary, **do not force installation**. Resolve the preflight or
restart fresh guests. Once connected, resume both emulators, navigate
to Arcade > i.LINK Battle > Compete, and select a track and car.

Use `status` and `race status` to inspect PFIM, PFIS and PFWE host
counters. `stop all` terminates the owned cohort; `quit` closes the
manager. A new cohort requires **fresh** emulators, not attaching a new
host to old guest hooks.

**Windows:** This GT3 native owner-managed route currently requires
Linux because its process identity and private Unix PINE socket safety
checks are not qualified on Windows. Normal PiNE.LINK Cobra/card reader
support remains independently available on Windows.

## Explicit command-line access

For operators who prefer not to edit the INI, the **same** engine is
available through:

```sh
python pine_link.py --gt3 --pcsx2 /path/to/pcsx2 \
  --iso /path/to/GT3.iso \
  --profiles /path/to/profileA /path/to/profileB \
  --disposable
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
