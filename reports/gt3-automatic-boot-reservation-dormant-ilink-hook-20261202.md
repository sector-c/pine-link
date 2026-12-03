# GT3 USA v1.10: first live automatic boot reservation and dormant i.LINK hook

Date: 2026-12-02. **Experimental research branch only.** Neither normal PiNE.LINK nor the existing working multiplayer relay was modified.

## New result: a cold-boot patch executes a guest bootstrap without debugger intervention

A complete original GT3 USA v1.10 ISO (3,878,649,856 bytes), original PS2 BIOS and stock PCSX2 2.9.129 were tested in independent disposable Linux/Xvfb profiles with PINE enabled. The initial implementation placed a trampoline outside the bootloader's PT_LOAD region at `0x0104DF00`. That location was overwritten, so the heap remained original; this run failed. A revision moved the bootstrap into an original 52-byte NOP gap inside bootloader .text, `0x0101B78C..0x0101B7BF`. The original ELF checksum, CORE checksum, bootstrap handoff word, delay slot, data words and code cave are admission-checked.

At `0x01000650`, the research-only boot pnach replaces the original `JAL exec_ps2_with_sbus_cleanup` with `JAL 0x0101B78C`. The original delay slot `a1=2` at `0x01000654` is untouched. The 12-instruction stub:
1. After ImageLoader has decompressed CORE, writes `heap_start=0x004BAC0C` at `0x003531D0`.
2. Writes `JAL 0x004B2C10` (`0x0C12CB04`) at the original Arcade i.LINK dispatch `0x001152CC`, retaining its `move a0,s0` delay slot at `0x001152D0`.
3. Tail-continues into the original `exec_ps2_with_sbus_cleanup` wrapper at `0x01016F70` without altering original `ra`, `a0`, `a1`, `a2`, `sp` or `gp`.

**Stock PCSX2 live PINE observations without manual debugger intervention:**
- `0x003531D0 = 0x004BAC0C`: the boot stub's write survived CORE startup.
- `0x003531C8 = 0x004BAC10`, `0x003531CC = 0x01A453F0`: GT3's own allocator initialized from the new boundary, which is precisely 32 KiB above its original `0x004B2C10` start.
- First allocator header = `0x004BAC10`, terminal arena address = `0x01F00000`, and 59 address-ordered blocks scanned without broken pointer links or overlapping any bytes of `[0x004B2C10,0x004BAC10)`.
- `0x001152CC = 0x0C12CB04` and `0x001152D0 = 0x0200202D`: CORE retained the handoff-installed dormant i.LINK dispatch hook without requiring a hot PINE code patch.
- PCSX2's log confirmed 13 game pnach lines applied from the isolated profile; the game continued rendering its original opening sequence.

This is **pre-heap reservation**, NOT GT3 `malloc`. It avoids allocating an arbitrarily guessed free address by shifting the allocator's genuine first-use arena boundary. The full game's behavior after transition into a race has not been validated, and other code's use of the excluded region should be watched.

## Important complication: the region's contents cannot be installed during boot

A separate 12-instruction test wrote a `PINE` sentinel directly into the excluded region during the bootstrap, but a later read showed zero. Consequently, **the boot stub must not assume payload bytes stored in that range during the boot handoff survive to gameplay**. The heap boundary itself and the CORE's JAL survived. The likely cause is an additional memory-clear operation, but exact timing/cause is **not traced**.

To address this, a second research stage uploaded a 12-instruction marker shim via PINE **after** heap initialization. It checked exact post-boot game code and allocator values before any write, required an empty payload and sentinel address, and individually read back every uploaded instruction word. This passed in two disposable emulator attempts. The shim at `0x004B2C10` would set a marker at `0x004BAC00` and call the original `runILink` at `0x00114FC0` with its original `a0` before returning through the normal caller path.

**Crucial limit:** The marker remained zero throughout the test because the live game was in its intro/attract racing footage, *not an observed i.LINK selection*. The shim has **NOT been proved to execute**; JIT coherence on first execution remains unverified. Merely writing and reading words via PINE is not a CPU execution test.

## Safety and production gating
- The pnach with a redirected i.LINK dispatch is **unsafe without the post-init upload**. Selecting i.LINK before a valid shim is uploaded could jump into zero RAM. This patch MUST NEVER be installed as a normal launch until the race condition is eliminated with a guest-side fallback/ready handshake.
- No automatic PiNE.LINK host integration or no-pause code execution has been established. The pnach was explicitly installed into disposable test profiles only; the shim was uploaded with a separate explicit test CLI.
- The original EE code cave had no direct J/JAL or PC-relative branch target in an offline original-.text scan, but this does not prove absence of indirect code/data references.
- Do not infer race completion, compatibility with save-state loads, real PFIM/PFIS/PFWE I/O or a validated 14-hook relay installer.

## Research files
- `research/gt3/experimental_boot_reservation.py`: strict SHA-locked original game admission and **non-installing-by-default** pnach generation.
- `research/gt3/experimental_postinit_marker_shim.py`: strict guarded and readback-verified isolated PINE upload of guest marker shim; not enabled by normal PiNE.LINK.
- `tests/test_gt3_experimental_boot_reservation.py`: synthetic geometry, ABI, return and fail-closed checks.

Local original-binary regression set: **7 tests passed**. No original game binary, BIOS, firmware, save-state, fonts or copyrighted game code is included in the repository changes.

## Immediate next test
Navigate to the actual `I.LINK Battle` mode with the shim installed and assert the marker `0xDEADBEEF` appears **through guest execution**, then verify no guest TLB faults and that the original `runILink` still receives proper arguments. Only after this milestone should production-level automatic ready signaling, race-state ownership, adapter relocation and EE JIT safety be implemented.
