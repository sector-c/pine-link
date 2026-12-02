# Cobra EX/JP shoot-to-insert integration

The bundled `--reader-auto` CLI now defaults to `--reader-insert-mode ui`.
The JVS Start implementation remains removed. `manual` and `automatic` are
explicit compatibility modes; original `0x80` ejection and card locking are unchanged.

## Native signals

Original EX phase 28 dispatch at 0x205bf0 calls 0x21ec70; JP phase 28 at
0x205d30 calls 0x21edb0. Both handlers select YES for X 1..309 and NO for
X 331..639. YES plays sound 0x0e but does not return a menu selection result;
NO returns 2 after sound 0x0d. The original aim-validity routine checks bounds
X 1..639 and Y 1..447. EX 0x2f9250 / JP 0x2f93d0 zero coordinates if
processed switches & 0x0400 (offscreen sensor). Trigger is 0x0800.
The actual and mirrored phase are both checked to avoid a stale phase after NO.
The latest gate checks raw and processed coordinates, requires a fresh release
then press, and limits missed-edge fallback to a recent valid YES sample.
PINE sampling uses the existing leased connection and adds no guest writes.
The two reader processes exchange a private random token per native read
operation; old or mismatched tokens cannot authorize a new read. The card
model validates the selected filename and acquires its existing lock.

## Live results

Stock supplied PCSX2x6 v0.2.22 Linux, original EX and JP, disposable settings,
one synthetic 69-byte card fixture per revision, existing PINE hub/reader.
In each revision: real initialization, `0x33` RUNNING then WAITING; gun shot
on YES produced `READER CARD UI SHOT INSERT REQUESTED`, `R=31 P=30 S=33`,
then `R=31 P=30 S=30`, INSERTED, original `0x80`, EJECTED, REMOVED, final
`R=30 P=30 S=30`. The game rejected the synthetic track as a real player and
continued the original card UI. This proves the transport and shoot-to-insert
path, not successful login or persistence of a genuine player profile.
The live trials were performed before the final short-gap fallback tightening;
that final tightening is covered by unit tests rather than a separate emulator
run. Earlier EX UI trace showed NO advances phase 28 to 29/30 with no insertion.
Live offscreen rejection on the final candidate and native Windows hardware
remain to be checked. Offscreen, NO, center, other phases, stale aim, busy
cards, held trigger, stale token, missing selection and repeated read/eject
cycles are covered by automated tests. Linux reader/bridge workflow suite:
233 tests passed. No original game data or synthetic card fixtures included.

Source based on user's uploaded pine-link-main(14).zip and the intervening
local removal of JVS Start. No GitHub main update performed; merge against
current main before replacing concurrent project changes.
