# GT3 fileless native-allocation two-console integration: verified native RPC (December 2, 2026)

## Verified new result

The reconstructed late allocator route now reaches both original guest workers using **entirely PINE-delivered RAM hooks**, with **zero user pnach files**, **no modified or duplicated GT3 ISO**, **stock PCSX2 2.9.129**, **no emulator pause**, and two separately owned disposable original USA v1.10 GT3 VMs.

First entry to visually verified I.LINK Battle: both unarmed CORE gates executed GT3's actual memalign(64,32768), each returning 0x01D205C0. The real game allocator Rep headers attested native ownership. The host verified and staged two dynamically relocated 2,468-byte packages, each SHA-256 66838b5a0686d70bb29f9f27e0e7e44dfed0d5d87cc425f4aa0007287551dc53. Each package contains the 1,792-byte native EE worker and 676-byte 13-site guest installation transaction. Both original hook inventories remained untouched before arming.

The dynamic host attached to two original peers with zero preinstalled workers, dynamically mapped native mailboxes to pointer+0x1000, then armed both independent CORE READY pointers. The first entry returned to the original Arcade menu, allowing the two GUIs to visually confirm I.LINK Battle still highlighted.

On the **second** original i.LINK selection, both guests installed their original 13-hook sites, both installer status words changed from 0 to **2**, and the original native workers became ready. By explicit run end, **4/4 PFIM requests/completions**, 10 callbacks, zero reported host faults, PFIS zero, and two installed worker statuses [2,2] were verified from the live host trace. This is **not** a race-traffic, result-screen or repeat-race qualification. The exact owned emulator processes were disposed at run completion; do not represent forced termination as graceful shutdown.

## Critical correction identified through original CORE disassembly

Original GT3 at 0x001152C8 explicitly executes the 32-bit instruction 0x8F8595D4 (lw a1,-0x6A2C(gp)), then JAL runILink at 0x001152CC and the move a0,s0 delay slot at 0x001152D0. Original runILink checks a1 immediately at 0x00114FE8 (bne a1,zero). The first new fileless gate erroneously left memalign's size argument 0x8000 in a1 when passing control to runILink. That explains a repeatable wrong path into single-player track selection in earlier live staging runs.

The revised four-span MIPS gate, research/gt3/guest/fileless_late_gate_v3.S, places an ABI-restoring 24-byte tail into the newly verified empty original CORE after-return region [0x00308080,0x00308098), preserving the original a0=s0, original return address 0x001152D4 and replaying the exact GP-relative a1 load before stock runILink. The other original CORE spans remain 0x00285824 (28 bytes), 0x0028E760 (32 bytes), and 0x00308100 (40 bytes). Complete original CORE digest, exact original instructions, zero padding and negative static direct-reference scans are admission checks. Static evidence does not prove indirect-reference or long-term ownership safety.

## Integrated research source and validation

- research/gt3/fileless_late_gate_v3.py and research/gt3/guest/fileless_late_gate_v3.S: compile and audit original-ABI-preserving four-span gate, with distinct native allocation and host installer READY addresses.
- research/gt3/fileless_dynamic_guest.py and research/gt3/guest/dynamic_transaction_candidate.S: dynamic 13-hook relocation, original late PFIM/PFIS/PFWE adapter, transactional hook readback and original cache calls.
- research/gt3/fileless_dynamic_cohort.py: owner-bound two-phase upload, attach, arm, dynamic mailbox relay; fail closed and dispose owned VMs on uncertain state. Never host-write the thirteen original instruction sites.
- research/gt3/arcade_ilink_visual_guard.py: image-only strict research menu selection guard, used before both original i.LINK Cross inputs. The screenshots attest the correct game option rather than a blind Down count.
- tests/test_gt3_fileless_late_gate_v3.py, tests/test_gt3_fileless_dynamic_guest.py and tests/test_gt3_fileless_dynamic_cohort.py: original CORE, linked MIPS instruction interpreter, native data-layout and failure-injection checks.

A combined focused original-CORE suite passed **59/59** (including legacy v2 regression and image guard). This does not assert that all repository CI is green or that the stage is production qualified. Live v3 results, screenshots and trace are separately preserved in the user-facing evidence package; no original BIOS, emulator or ISO bytes are in this repository report.

## Remaining release blockers

No real PFIS traffic on the **fileless** path has been demonstrated yet; the reconstructed earlier boot-gated path separately achieved 5,053/5,053 PFIS completions but is a different boot method. Further qualification requires a third i.LINK selection after both workers ready, original settings/Compete negotiation, race PFIS, controlled race exit/reentry, save-state or reset safety, and proper process teardown. The new CORE after-return caves are not formal GT3 allocator-owned memory and PINE hot-hook code coherency has only case-specific evidence. Keep normal main route unchanged and PR #81 draft.
