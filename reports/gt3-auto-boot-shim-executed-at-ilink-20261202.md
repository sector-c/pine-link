# GT3 USA v1.10: live boot-shim execution at I.LINK Battle selection (2026-12-02)

## Result

**Passed: real guest-side execution of the automatically bootstrapped post-CORE i.LINK dispatch shim on stock PCSX2.**
**Not passed: a two-console i.LINK connection, race or finish transition.**

The test used complete original GT3 USA v1.10 ISO (`PBPX-95503`, CRC `8AA991B0`), original BIOS, PCSX2 2.9.129, a fresh private XDG profile and Xvfb display `:116`. A research-only `8AA991B0.pnach` installed the known post-CORE trampoline and dormantly redirected `ArcadeControl::mainLoop` i.LINK callsite `0x001152CC` to `0x004B2C10`. The shim was uploaded through PINE **after** startup and verified by readback. No debugger interaction, manual EE register manipulation, modified game ISO or replacement IRX was needed.

### Verified live sequence

1. A read-only PINE heap audit established `heap_start=0x004BAC0C`, `heap_base=0x004BAC10`, `heap_size=0x01A453F0`; 22 sampled initial allocator blocks had no chain errors. The 32 KiB reservation `[0x004B2C10,0x004BAC10)` is excluded from GT3's allocator.
2. The upload client verified all 12 guest MIPS instructions at `0x004B2C10`, the original delay slot `0x001152D0=0x0200202D`, the redirected `JAL=0x0C12CB04`, and the initial execution marker at `0x004BAC00` was **zero**.
3. Via stock DS2 keyboard mappings (Cross `K`, Triangle `I`, Down arrow), the real game reached the visible **Arcade Mode** selection screen. Six Down presses highlighted **I.LINK Battle**, visually confirmed in `highlight.png`.
4. Pressing Cross once caused PINE to read **`0xDEADBEEF` at `0x004BAC00`**. That value is written by the shim using guest EE store instructions `lui t1,0xDEAD; ori t1,t1,0xBEEF; sw t1,0(t0)`, not by the host PINE uploader. This proves the automatically hooked i.LINK menu path executed the uploaded code in the excluded region under PCSX2's EE recompiler.
5. To eliminate the possibility of a single stale marker, the research client set **only the marker data word** back to zero using PINE, confirmed zero readback, selected I.LINK Battle a second time, and verified the marker returned to **`0xDEADBEEF`**. Shim instruction bytes were unchanged. Repeated execution passed.
6. The original PCSX2 process remained live, and the emulog did not report TLB misses/fatal EE exceptions at the final check. The game was still visible on the Arcade selection screen after the attempted i.LINK entry; it did not reach a negotiated link state.

### What is established

The real guest reached and executed the *uploaded* MIPS shim twice from the boot-reserved `0x004B2C10` address without debugger intervention. The original `runILink` was called by the shim, after which the game returned to the menu without a connected network peer. This is a **concrete positive JIT code execution test for this entry path**. It is not a generic assurance that the full 14-hook adapter can be hot-installed safely or that any modifications to already-JITted CORE instructions will be invalidated.

### Why the race did not start

The resident payload in this experiment is **only a 12-word marker shim**. It does *not* install the full existing PiNE.LINK GT3 native EE adapter, 14 integration hooks or PINE host PFIM/PFIS/PFWE transport. In normal main PiNE.LINK, `docs/gt3-normal-startup.md` still requires both owned emulators to be paused before the existing 14-site adapter installation and only then permits entering i.LINK Battle > Compete. Simply running two boot-reservation/shim instances without the relay would not result in a functioning race.

**Outstanding milestone** is to convert this verified dispatch entry into a **guest-initiated, fail-closed full-adapter installer** coordinated with the already-working relay, protecting against i.LINK selection before readiness and demonstrating safe recompiler behavior for each integration site. Do not enable this research pnach on normal PiNE.LINK, as the dormantly redirected JAL can jump to unpopulated RAM before shim upload. No main or working relay modifications were made.

### Local evidence
- `gt3-race-attempt/heap.json`: initial heap verification.
- `gt3-race-attempt/shim.json`: all 12 uploaded words and original signatures.
- `gt3-race-attempt/select.png`, `highlight.png`, `ilink-after.png`: actual stock game menu and i.LINK selection.
- `gt3-race-attempt/two-selection-result.json`: repeated marker readback and revision signatures.
- `gt3-race-attempt/repeated_dispatch_probe.py`: additional guarded marker attestation client, not a networking adapter.

No game content, BIOS or savestate committed.
