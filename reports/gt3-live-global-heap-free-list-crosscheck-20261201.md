# GT3 USA v1.10: live free-list cross-index verification (2026-12-01)

## Purpose
Follow up the original 30-second address-chain audit by checking the **separate free-list doubly linked index**, which the earlier read-only probe did not traverse. This can catch missing, duplicate, incorrectly marked, or incorrectly linked free blocks before investigating future adapter-owned allocations.

## Environment and method
- Original complete GT3 USA v1.10 ISO, 3,878,649,856 bytes.
- PCSX2 2.9.129, Xvfb, isolated profile, standard PINE Read32 API via Unix socket. No EE writes and no game modification.
- Walked the global allocator object at `0x004A9EC0`, address chain from `0x004B2C10` to `0x01F00000`, and free-list chain from allocator word +0x0C. Checked that the free-list node set equals the set of address-chain blocks without allocated markers `0xFFFFFFFF`, with valid predecessor pointers and no cycles.
- The capture process was interrupted at its outer execution timeout, so only **the first four initialized snapshots** are reported. No full-duration run is claimed.

| Wall-clock since boot | Total blocks | Allocated | Free blocks | Free-list nodes | Allocated payload bytes | Errors |
|---|---:|---:|---:|---:|---:|---|
| 10.01s | 18 | 10 | 8 | 8 | 2,487,616 | 0 |
| 12.52s | 28 | 15 | 13 | 13 | 4,660,800 | 0 |
| 15.02s | 46 | 29 | 17 | 17 | 6,398,688 | 0 |
| 17.53s | 59 | 37 | 22 | 22 | 11,650,160 | 0 |

An earlier live survey already recorded steady counts of 37 allocated / 22 free in later idle samples, but that earlier run did **not** walk the separate free-list index. Do not conflate the two experiments.

## Reproducible validator
`research/gt3/heap_freelist_validator.py` exposes `inspect(read32)`, allowing the existing `research/gt3/global_heap_chain_probe.py` client to supply PINE memory reads. It reports initialization, block counts, payload bytes, and consistency errors. `tests/test_gt3_heap_freelist_validator.py` checks valid synthetic metadata, missing free nodes, free-list cycles, mixed allocated/free markers, and an uninitialized object. These five tests **passed in the local analysis copy** before committing them to the research branch.

## Limits and next test
This is **not an atomic snapshot**; the guest may allocate/free during a read series. An unchanged first/last allocator object reduces but does not eliminate racing. This also does not create or reserve any block. The observed blocks belong to GT3. Persistent adapter ownership remains unproved until an actual separate allocation exists and survives Arcade exit/reentry and a link-session lifecycle. No claims of executed injected code or a completed race.

No production/relay changes.
