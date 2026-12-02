> **Later successful qualification:** This page documents the *earlier failed attempts*, not the current state. A subsequent fresh four-span ABI-preserving gate run reached **both guest installer statuses 2/2**, both native EE workers ready and **4/4 original PFIM completions with no .pnach or pause**. See [the successful live PFIM checkpoint](gt3-fileless-native-two-console-pfim-20261202.md). Full PFIS/results remain unverified for the fileless dynamic route.

# GT3 late native-allocation fileless cohort integration checkpoint (2026-12-02)

**Status: the importable native allocator/relocator and owner-managed two-console staging path reached live stage + arm. Full fileless 13-site guest execution and PFIM/PFIS transport are NOT yet qualified.** This is research only. Keep the independently live-verified pre-heap-gate no-pause adapter and main's existing pause-gated startup intact.

## What the stock-emulator dual-console runs verified

Two freshly owned, disposable stock PCSX2 2.9.129 original USA GT3 v1.10 guests, original ISO never copied or modified, private profiles with `EnablePatches=false` and no external `.pnach` files, each with its own Unix PINE socket. The reconstructed three-span CORE fallback/allocator gate was uploaded through PINE after original global heap initialization. Original driver states and owner PIDs were checked before staging.

After a real Arcade I.LINK selection, **both native GT3 allocators returned `0x01D205C0` within their respective isolated EE address spaces**. Both 32 KiB allocation headers passed live ownership checks. The host built and uploaded separate guest-native 2,468-byte adapter/13-site installer images into those owned blocks, payload SHA-256 `66838b5a0686d70bb29f9f27e0e7e44dfed0d5d87cc425f4aa0007287551dc53`, with exact readback. Both READY words remained zero until `FilelessDynamicHost.attach()` passed with **2 peers, zero preinstalled**. Both separate CORE READY pointers were then armed. The original 13 guest hook sites had not been written from the host.

A screenshot-attested run at t=66.623/80.339s confirmed the exact I.LINK Battle highlight on both consoles immediately before the first activation, then completed stage + arm at t=83.384s. All these milestones occurred with no emulator pause or boot patch file.

**Unverified:** neither console has reached guest installer status `2` in the fileless dynamic-path experiments, and there are no fileless PFIM or PFIS completions from this dynamic cohort. Do not combine these results with the *separate*, already-established pre-heap-gate no-pause PFIS milestone.

## What stopped each later stage

- The first end-to-end runner allowed a background relay thread and a foreground diagnostic read on the **same PINE socket** concurrently. It failed with malformed identity/readback and an apparent code mismatch. This was a transport serialization defect; the guest code corruption was *not independently established*. The research `Pine` class now uses an `RLock` around the entire framed request and response, including close. The separate real-socket regression sends **100 concurrent requests through one connection** and receives all correct responses.
- Several original controller runs confirmed Arcade I.LINK highlighted, but the held Cross input was followed by original **Super Speedway track selection**, not a second clean I.LINK choice. The full guest installer remained at status `0`; no hooks were installed. This is a user-interface/control-sequencing blocker or a possible original-game flow issue, **not a validated guest execution failure**. A reproducible screenshot observer is now committed to avoid blind repeated input. It rejects loading/track screens and the original bright red GT3 main title. The classification logic is bound to the verified private Xvfb capture geometry and is **not** an official game UI API.
- A subsequent dual-console short-Cross attempt ended with a broken PINE socket. The local Linux memory cgroup was capped at **4,294,967,296 bytes** and `memory.events` recorded **one OOM kill** during the research attempts. Because no unambiguous per-process memory-cause correlation was captured, the disconnect is not attributed uniquely to OOM or to the guest installer.
- An optional single-guest isolation runner encountered early GUI classification before guest installation. Its classification was corrected; competing concurrent emulator experiments limited the follow-up. No single-guest 13/13 live result is claimed.
- Experimental PCSX2 processes were disposable; no hook was uninstalled or memory freed while running. Earlier report traces show SIGKILL exits after bounded shutdown, **not graceful guest exit**.

## Hardening committed to research PR #81

1. [`live_native_alloc.py`](../research/gt3/live_native_alloc.py): serialize all requests/replies per PINE Unix socket across the host and diagnostics.
2. [`tests/test_gt3_pine_serialization.py`](../tests/test_gt3_pine_serialization.py): actual concurrent socketpair-framing test and closed-connection failure test.
3. [`fileless_dynamic_cohort.py`](../research/gt3/fileless_dynamic_cohort.py): fail closed with peer index and first mismatching payload byte (instead of an ambiguous checksum mismatch).
4. [`tests/test_gt3_fileless_dynamic_cohort.py`](../tests/test_gt3_fileless_dynamic_cohort.py): corrupted relocated guest payload must be rejected without continued host servicing.
5. [`arcade_menu_observer.py`](../research/gt3/arcade_menu_observer.py) and [`tests/test_gt3_arcade_menu_observer.py`](../tests/test_gt3_arcade_menu_observer.py): screenshot-based research menu admission; original Arcade / I.LINK / course / main title / black-frame controls.
6. Earlier source already in PR: [`fileless_late_gate_v2.py`](../research/gt3/fileless_late_gate_v2.py), [`fileless_dynamic_guest.py`](../research/gt3/fileless_dynamic_guest.py), [`fileless_dynamic_cohort.py`](../research/gt3/fileless_dynamic_cohort.py), and corresponding MIPS guest sources and tests.

**Combined local focused regression:** 45 tests, no failures or errors, **one skipped** original-private-media test. This does not establish live two-console race functionality.

## Immediate exit criteria for this route

1. Run the installed gate + relocator on **one** truly disposable stock guest within the memory cap, verify status `0 -> 1 -> 2`, all 13 original instruction words and cache-maintenance calls, with no host writes to those sites, no `.pnach`, and a UI-confirmed i.LINK choice.
2. Run two owned instances from the same clean base with a serialized host and proper screenshot-attested, one-shot Cross input. Require `[2,2]`, two ready EE workers, original PFIM request/completion activity and then PFIS frames on the track. Record full per-peer trace, no invented zero-error claim.
3. Keep the allocated block alive across an abandoned race -> Arcade -> re-entry, repeated hooked entry, reset and exit. Prove no borrowed CORE cave is reclaimed and fail closed on any mismatch.
4. Integrate an explicit owner-managed opt-in startup with a rigorous UI input contract and verified teardown. Do not merge the fileless path as production simply because code compiles or staging succeeds.

No copyrighted game files, BIOS, emulator executables or user save states are part of this PR report. The original GT3 ISO and ordinary PCSX2 installation remained untouched.
