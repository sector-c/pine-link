# PH-06.03 verification checkpoint (2026-11-28)

**Two-player explicitly armed automatic staging: live PASS. Full race/results and post-race membership: not qualified.**

The supplied GitHub ZIPs were integrity-tested and their embedded source commits verified: main `c650121d7dc345c70fe0d7993565c6f1eea3b3b8`, continuation `63c2e5d5977a6bdecc09368c333ad4b52147ecc2` (PR #12). Debian 13 x86-64, Python 3.13.5, stock PCSX2 2.9.129, isolated Xvfb displays, software GS, separate disposable profiles and local Unix PINE sockets, original GT3 PBPX-95503/8AA991B0/1.10. Compatibility patches, game fixes and cheats disabled.

## Offline checks

- Main: 663 collected, 654 passed, nine native-Windows skips, zero failures.
- Continuation: 671 collected, 662 passed, nine native-Windows skips, zero failures; all eight added tests passed.
- Entire existing GT3 guest-build workflow shell step ran locally with exit 0. Repeated normal and cooperative-stop builds were byte-identical at both proposed arenas.
- Dependency and wheelhouse ZIP integrity checks passed. Generic libarchive extraction failed on the split archives, but supplied 7zz 26.06 successfully extracted the selected emulator/source/BIOS and complete original GT3 ISO. Not a full CRC test of unrelated TC3 contents.
- GT3 CORE embedded signature verified, all 14 EE and eight IOP executable anchors matched, bootstrap XOR CRC 8AA991B0, expected menu labels found. Static corroboration is not a verified live race-result object mapping.

## Live evidence

The owner-thread harness invoked actual Launcher.command methods launch, autostage CONFIRM, connect, status and quit, with the hub tick and staging service. This was not a test of the stdin reader. Normal controller input and emulator pause were used; no game role, race or result data was injected. The existing managed installer performed adapter installation.

Both real launcher-owned VMs were automatically discovered, exact metadata and process identities confirmed, protocol selected. Armed staging requests waited while running. At fresh Arcade, emulator F8 pause produced status 1; both requests reserved and became staged without manual stage commands. Independent stage leases 1 and 2 transferred to shared resident session 3 via explicit connect. Both resumed, entered i.LINK, and reached native role settings. Role selection stalled; normal Triangle input returned both to Arcade and staggered i.LINK reentry reached settings again in the same resident session and original processes, topology generation 4. Subsequent role confirmation reached a mixed waiting/settings state, not race entry. Race diagnostic remained pre-frame, completed=false.

Final pre-disposal checkpoint: 4,242 host polls; 5,322 actual PFIM requests/completions (2,457 and 2,865), zero PFIS requests/completions, zero PFIS failure/future/cancelled replies, 219 callbacks published, zero stale callbacks discarded, 5,110 coalesced key announcements, both native workers ready, heartbeats 37,259 and 34,030. No OOM kills observed. Both owned processes exited -9 and hub cleanup_failed=false, no PINE socket remained. Xvfb was stopped during disposal wait; this is containment/process-exit evidence, not graceful shutdown or native hot-free.

Setup obstacles: initial wrong settings path opened first-run wizard; corrected nested PCSX2 profile location. Audio backend fell back to null; Xauthority issue corrected before successful navigation.

## Remaining gates

Positive live two-player automatic staging is demonstrated. Negative gate cases are offline-tested, not individually live-qualified. No automatic launch, pause or navigation. No post-PFIS race activity or normal finish/results observed in this run. Same-process pre-race menu reentry demonstrated, not post-completion reentry. No mid-race or post-race membership unlock, native Windows or production claim. Existing PH-06.02 pre-race qualification remains unchanged.

## Retained evidence (outside Git)

Live log SHA-256 `a33cd985a3e10925bf8f0cfa0b3760f686e17e2097d11ffd0cd890d08d593270`; main regression log `47163d477e22a4a83023941d89fd4e09b1824d59289d3bc41db2c55216097e2d`; continuation regression log `cf76ab04f9b55b45e7ae9f94e016a90ace1960318289b0f6ccffccc8446d1528`. Evidence bundle includes raw logs, screenshots, static and build reports, and local harness; no BIOS, ISO or proprietary binaries committed.
