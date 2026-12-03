# GT3 automatic i.LINK bootstrap: real 14-hook adapter fits aligned reserved arena

**2026-12-02, supplied checkout pine-link-main(15).zip; LIVE heap layout verified.**

The existing full GT3 native EE adapter and 14 original hooks were inspected in the actual supplied checkout. The old automatic boot reservation from 0x004B2C10 to 0x004BAC10 fails the working adapter's 64-byte alignment rule: a full 0x8000 bytes starting at 0x004B2C40 ends 48 bytes beyond that boundary.

**Corrected collision-free layout:**
- Original successful 12-instruction i.LINK shim: [0x004B2C10,0x004B2C40).
- Existing relocated 14-hook native adapter: [0x004B2C40,0x004BAC40) (exact 0x8000 bytes, 64-byte aligned).
- CORE heap_start global at 0x003531D0: set to 0x004BAC3C instead of the previous 0x004BAC0C; game heap initialization aligns to 0x004BAC40. This changes one boot-stub instruction, from 0x3529AC0C to 0x3529AC3C, leaving the existing i.LINK JAL and delay slot intact.

**Offline original-adapter compilation:** Used existing build_late_guest(Arena(0x004B2C40,0x8000)) and integration_plan(...,worker_entry='late-pfim'). Real compiled MIPS code size **1,792 bytes**, code SHA-256 **fbec4403b9ca36e65d0d30b61a916134e5b03624da8dff0ba2d34caaa4b0373a**. Exactly 14 distinct hook sites, none at 0x001152CC. The existing early SIF binding call at 0x00102AC8 has already run at an i.LINK menu installation boundary; use the late-PFIM worker but do NOT assume this already-executed binding call will run again.

**Live stock PCSX2 2.9.129:** Fresh disposable profile, complete original USA v1.10 ISO, new 13-word boot patch, no guest debugger or PINE writes. PINE observed heap_start=0x004BAC3C, initialized heap_base/allocator_first=0x004BAC40, heap_size=0x01A453C0, allocator_end=0x01F00000, i.LINK dispatch JAL=0x0C12CB04, original JAL delay slot=0x0200202D; 60 allocator blocks, 37 allocated, with **no detected pointer-chain errors**. Original bootloader cave had been cleared by the time CORE started. This proves the adjusted boundary in the running game.

**Regression suite in supplied checkout:** 27 passed plus 17 subtests (includes existing guest build, late PFIM worker, 14-hook manifest and managed-install regressions).

**NOT a full race:** The new runtime attempt only tested the adjusted boot reservation and existing adapter's offline relocation. None of the 14 hooks was installed into a live running game in this test. The marker shim can execute when selected, per preceding report, but does not transport PFIM/PFIS/PFWE. Existing managed relay installs these hooks only after pausing owned VMs. Safely applying multiple already-JITted hooks without pausing, coordinating guest/host READY before a link transition, and demonstrating two active consoles are still blocking gates. Do not enable this experimental boot patch in normal PiNE.LINK. Keep existing main relay untouched.

Companion source: research/gt3/automatic_adapter_bridge.py and tests/test_gt3_automatic_adapter_bridge.py.
