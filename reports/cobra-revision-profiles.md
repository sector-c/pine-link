# Cobra revision-aware System 2x6 bridge (research branch)

## Findings

The shared disk and language setting do not identify the loaded revision.
CBR1 and CBR2 both identify as NM00021 in the emulator. Their loaded code
anchors and original application headers differ: CBR1 emits J1, CBR2 U1.
The native receive header comparisons reference the respective strings.
The identified transport code is relocated by 0x180, the higher-level
receipt and dispatch code by 0x140, and the sampled data fields by 0x200
from CBR2 to CBR1. Do not apply any of those deltas globally.

| Field | CBR2 | CBR1 |
|---|---:|---:|
| Game TX source | 0075B170 | 0075B370 |
| Game RX destination | 0075A970 | 0075AB70 |
| Game context | 0075B970 | 0075BB70 |
| Completion flags | 00C741BC | 00C743BC |
| Transport descriptor | 00C751C0 | 00C753C0 |
| Native receive header string | 00551570 | 00551770 |
| ACK/expected-sequence code | 001D1E80 | 001D1FC0 |

## Changes

- Shared immutable Cobra profile records with 12 independently checked
  anchors per revision. Detection is independent of menu language.
- Observer selects the profile before reading transport data and
  rechecks it after each sample. The existing check() return contract
  is retained.
- Experimental paused relay selects and pins a common revision,
  validates the native packet header, uses revision-specific data
  offsets, and retains prior role, readback, frame counter, ACK,
  sequence, pause and latched-error checks.
- No header rewriting, no mixed-revision link, no automatic writable
  registration, no changes to PiNE_GO or retail protocol registry.

## Verification

Source-only local copies of both modified engine modules and both test
modules were reconstructed from the GitHub text and Git blob hashes
matched the committed versions exactly. Direct clone was unavailable
(DNS failure). Compilation and all 30 focused System 2x6 unit tests
passed (14 observer, 16 relay). Full repository suite was not run.

Two original 128 MiB archived EE slot-3 images were decompressed:
- CBR1: CTA-JP-Checkpoints-EXP-04-011.zip, slot 3,
  SHA256 0633fa0e5521f6cc8b0a4778334deabd494f4625263d9a02327b8bdc13cce2cd.
- CBR2: CTA-Checkpoints-v001(1).zip, slot 3,
  SHA256 a6a380331e15947973eb4942ecf93835b89ec5ce7d22fb22cfd7235710568bf1.

On both unmodified memory images, all 12 anchors, observer.sample and
role-0 FrameRelay.inspect passed using a read-only offline PINE-shaped
adapter (synthetic metadata/status). Both contained native TX length
55, 54 source bytes, mode 2, state 513, base flags 1, zero RX lengths
and zero ports. CBR1 source began J1 and CBR2 U1.

Additional copy-on-write offline pair simulations passed for each
revision: role 1 selector and flag were simulated in the second copy,
the language byte was toggled on the first, one bounded exchange ran
with a simulated native receipt callback, and 15 aligned writes per
peer targeted only the appropriate RX and completion fields. Mixed
CBR1/CBR2 copies with identical synthetic metadata were rejected before
any writes. Original EE image hashes remained unchanged. These are
not native guest execution or evidence that the JP role-1 transition
actually produces base flags 9.

## Limitations and next qualification

No new live emulator session, no actual JP peer packet consumption,
no actual co-op gameplay, no cold restart, no Windows timing
qualification. Existing EX live findings predate the shared refactor.
Keep this branch experimental and leave main untouched until a fresh
two-instance JP run and EX regression validate native role binding,
ACK/sequence consumption, inputs, shared damage and transitions.
Test both language settings separately; do not assume changing a byte
in a snapshot proves live asset switching. Mixed revisions require
a separate protocol compatibility study, not a header substitution.
No proprietary game binaries or raw memory dumps committed.
