# Cobra late reader with stock PCSX2x6: isolated experimental CLI

**Research status (2026-12-01).** This is NOT an ordinary
`--reader-auto` feature, and the described CLI has not yet completed a
live full bundled-C1231LR card cycle. The previous successful late
font/eject trials used a simplified lab reader model. See
`reports/cobra-jp-late-reader-writer-probes-2026-12-01.md` for those
real-emulator results and why JIT-enabled late code patching is unsafe.

This standalone owner prototype lives only on the
`research/cobra-late-interpreter-bridge` branch (draft PR #75).
`Start.cmd`, `pine_link.py`, `hub/reader_auto.py` and
`hub/reader_lease.py` are unchanged.

## Preconditions

- Stock **PCSX2x6 v0.2.22** on Linux, original verified Cobra EX CBR2
  or Cobra JP CBR1; independent disposable emulator process and
  independent XDG profile. No existing PiNE.LINK writer for that VM.
- Set **IOP recompiler disabled before game boot** in that private
  profile's `PCSX2x6/inis/PCSX2.ini`:
  `[EmuCore/CPU/Recompiler] EnableIOP = false`.
  The research owner will read both this setting and the actual
  emulator startup log before permitting a late IOP code patch.
- Starting PiNE.LINK after PCSX2 has launched is supported, but this
  particular experiment needs to begin observing before at least one
  *new* original `0x10` retry. The measured original retry window is
  short. The lab cannot revive a game after all retries have ended.
- A **genuine original UART init retry** must be newly witnessed,
  complete, stable and consumed; stale nine-byte TX history cannot
  grant access. The original RX must not have another reader's bytes.
- No unannounced VM GUI Reset, savestate load, emulator process
  replacement or concurrent writer. PINE has no atomic guest pause or
  reset fence and an unsafe reset previously crashed PCSX2x6.
- A **new, marked disposable XDG profile root** must be the *running
  emulator process's* `XDG_CONFIG_HOME`. Merely creating a random
  directory marker does not authorize another emulator's process.

## Research-only command

The operator must independently know the exact Linux process ID,
start ticks and separate PINE socket of the disposable PCSX2 instance.
The script does NOT launch or terminate PCSX2.

Create this exact UTF-8 text file in the isolated profile's XDG config
root (not anywhere under the user’s main emulator configuration):

```text
.pine-late-research-disposable
I CONFIRM THIS PROFILE IS DISPOSABLE
```

Then, **only** for that separately created disposable profile:

```sh
python -m research.loco.stock_uart_late_lab \
  --pine /absolute/disposable/run/pcsx2.sock \
  --profile-id cobra.jp \
  --expected-pid 12345 \
  --expected-start-ticks 123456789 \
  --profile-root /absolute/disposable/config \
  --seconds 90 \
  --confirm-disposable \
  --research-late-guest-writes
```

The placeholders are not guesses about the reader or a real user
environment: substitute verified actual process-generation data from
the same isolated PCSX2 process. **Do not run this experiment against
your active regular PiNE.LINK cabinets.**

The CLI creates a fresh private Unix socket, a new bundled
`adapters.reader.c1231lr` subprocess and temporary `cards/`. It
opens only one PINE socket to the emulator and pins that socket's
generation. The late `OwnerBridge` subclass requires an exact original
code fingerprint and matching Linux SO_PEERCRED PID, start ticks, boot ID,
running VM state, corroborated **interpreter** mode, and a fresh,
unambiguous original retry before doing the one-time three-word
96-byte IOP workaround. Its original-code source values must match
before writes and the replacements must read back exactly.

After model shutdown, the CLI emits only the names, byte counts and
SHA-256 hashes of numbered `card.bin.N` files; no player card payload
or font content is dumped to console. The private directory is deleted
after a confirmed model exit. An unquiesced model leaves its temporary
directory quarantined and prints a warning; **do not reset that emulator
process** without checking that all PINE writers have stopped.

## What constitutes a completed late qualification

For each of EX and JP, in a fresh isolated real emulator with the
**bundled** reader and this very owner subclass:

1. Accept a second or later freshly witnessed `0x10` init and publish
   only its real corresponding ACK, ENQ and status.
2. Complete the original 32-font `0x7A` upload sequence without cursor
   bounds faults or fabricated replies.
3. Enter the actual CARD READER-WRITER service test and require
   genuine game-origin `0xB0`, `0x53`, `0x33`, `0x80` traffic.
4. Confirm the original game's status progress, correct 69-byte track
   write/readback equality and safe numbered-card save on disconnect.
5. Qualify repeated profile cold starts, interrupt, missing-VM and
   reader-model shutdown paths without losing or replaying traffic.
6. Preserve a separate **negative control**: JIT mode must be rejected
   before patching anything, even if a retry is witnessed.

Until all of these succeed, **no automatic late attachment is
enabled in PiNE.LINK main**. Switching off the IOP JIT is not an
authorized global setting or an application-managed emulator change.
