# TC3 / TC4 arcade foundation (experimental)

This is the first integration pass, not a claim of working cabinet links. Source:
maintainer-supplied TC3-LINK-PROTOCOL.md, TC4-LINK-PROTOCOL.md and four draft
profiles. Those reports distinguish static findings, single-VM loopback and
unverified inferences.

## TC3 (NM00012 JP / EX / US)

The existing ee-ring-relay-v1 packet validator is reused: 3 x 492-byte records,
64 entries, sum8 seed 1. Candidate profiles are built in, separate from the
retail registry and Cobra's role selector. All regions expose NM00012 through
PCSX2x6; CRC and independently ported code words select the build. ELF SHA-256
is recorded as offline provenance, NOT something PINE metadata proves.
Addresses use the existing 128 MiB KSEG0 conversion (verify on the live guests).
The node getter is checked separately from immutable code signatures so a
future node patch will not invalidate its own fingerprint.

Explicit read-only diagnostic (two local PINE ports or Unix sockets):

    python pine_link.py --tc3-arcade-probe 28011 28012

Checks original node getter, native node zero, cabinet LINKED, initialized
object, valid TX group and region header on both. No writes, no patch and no
automatic activation. Same-region pairs only. This does not establish changing
TX, actual ELF hash, complementary physical LINK AS settings, process ownership,
or live link success. Pairing is deliberately not wired to the normal hub yet.

Next: validate PINE address mode and metadata on two disposable owned guests,
record both native LINK AS values, independently verify ELF hashes, and run an
explicitly owned relay experiment with the existing NodeSession restoration
checks. The existing retail ring engine has non-atomic publication and duplicate
snapshot limitations; these need qualification on arcade builds. Confirm both
global states 1 -> 3 and object states 2 -> 3, then test mode selection, gameplay,
dropout, rejoin, and reset/restore. Only after that register arcade activation.

## TC4 (NM00032)

Separate transport: native INET/AN986 network never opened on the reported
PCSX2x6 test. The offline codec validates 0x440-byte data datagrams, 0x40 header,
payload bounds, MD5, first/last flags, and contiguous frame/block numbering;
the frame assembler caps the stream at 0x2800 bytes. Synthetic tests are not
native packet captures. The header byte order and strict size assumptions are
provisional. No guest reads or writes, socket handling, or synthetic boot fix.

Next: reproduce the legitimate boot path, establish the boot-latched role
settings, capture/validate native-format data blocks, choose a guest-owned
queue handoff or independently qualified paused stepping. Do not splice native
semaphore-protected lists with asynchronous PINE writes or force connected bits
as a production solution. The 120-frame ping watchdog and frame ordering need
separate qualification. Do not confuse game link state 3 with proof of gameplay.

## Tests

    python -m unittest discover -s tests -p test_tc_arcade_foundation.py

No changes to existing Cobra, GT3, retail TC2/TC3, SS2, registry, or automatic
activation behavior are intended. New CLI dispatch is explicit only.
