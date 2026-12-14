# Launcher cleanup

Use `Start.cmd` for native linking, `START_NATIVE.cmd` as its compatibility
alias, and `START_RELAY.cmd` for legacy relay options. The old per-game beta
folder, root Cobra test wrappers and dedicated RRV/TC3 command wrappers have
been retired. Historical entries below describe the launchers available at
that time. Maintained Python research harnesses remain available explicitly.

---

# Cobra reader defaults for PCSX2x6 v0.3.0 — 2026-12-14

PiNE.LINK now leaves Cobra cards and printing to the emulator by default.

- `Start.cmd` (also `START_NATIVE.cmd`) runs link only. `--readers` opts into
  legacy PiNE.READER; `--no-readers` remains accepted. Reader-specific options
  require `--readers`.
- `START_RELAY.cmd` defaults to link only; use
  `START_RELAY.cmd --windows-normal --reader-auto` for the legacy combined path.
- Native Cobra beta launchers also default to link only. Use `--readers` for
  the dedicated Python launcher or `PINE_NATIVE_READERS=1` for beta scripts.
- On PCSX2x6 v0.3.0+, disable the emulator's reader before enabling PiNE.READER.
  The program prints this reminder but does not change emulator reader settings.
- `TEST_COBRA_ALL.cmd` and `TEST_COBRA_READER.cmd` are marked as legacy tests.

The link transport is unchanged. Live linked Cobra qualification with the
PCSX2x6 v0.3.0 built-in reader remains pending.

---

# Native Silent Scope 2 link (experimental) — 2026-12-10

`START_NATIVE.cmd` now also hooks Silent Scope 2: Dark Silhouette USA (SLUS-20243) as it boots, recognised by its link code in memory. SS2 uses Sony's EE i.LINK socket library with the same RPC IDs and buffers as Ridge Racer V, so it shares the RRV socket shim and router (`research/ss2/` holds only its pin): nine socket calls go to the shim, only the game's receive thread ever waits, and the host only moves datagrams, so the frame rate is the unlinked one. Sides come from the game's own Link ID setting (Player1 / Player2). The router now has a newest-only cap (`Revision.latest`, used by SS2 only: at most 4 datagrams waiting per console), because SS2 reads only its newest message and its receive thread can fall a little behind; RRV and Time Crisis keep the full queue. A late hook prints `PINE.LINK CONNECT FAILED. HARD RESET GAME TO TRY AGAIN. (CODE n)`. Linux live (stock PCSX2 2.9.129): both hooked at boot, LINKED PLAY AVAILABLE, linked Story at Tower Bridge at full speed with each partner's scope on the other screen, console 2 hitting an enemy (+100) while console 1 showed PARTNER'S SHOT, re-adoption after a PiNE.LINK restart. Windows, a full mission and Duel are pending. See [SS2 native i.LINK](docs/games/silent-scope-2/ss2-native-ilink.md).

---

# PS2 Time Crisis II and Time Crisis 3: hook at the menus (experimental) — 2026-12-10

`START_NATIVE.cmd` no longer has to run before retail Time Crisis II (SLUS-20219) or Time Crisis 3 (SLUS-20645) boots. Start it any time before a linked game, for example with both consoles already at the main menu: each game is hooked within a second, and the LINK option, greyed until the other console is heard, lights up as on real consoles. After boot the game's receive thread is asleep in an IOP receive that never completes on stock PCSX2, so a late hook points the per-frame node call at a one-shot stub (`research/tchome/late_restart.S`). On the next frame it stops that thread and re-runs the game's own socket setup and receive thread start, now answered by the shared shim. Code 1 now only means the game was already in a linked game. Linux live (stock PCSX2 2.9.129, PiNE.LINK started with both games at the Arcade menu): TC2 LINK lit, opposite sides, linked Story to STAGE 1, 0 datagrams dropped; TC3 LINK lit, linked Story start on both, 0 dropped. Windows and combat are pending. See [PS2 TC2/TC3 native i.LINK](docs/games/time-crisis/tc-ps2-native-ilink.md).

---

# Native Gran Turismo 3 link (experimental) — 2026-12-10

`START_NATIVE.cmd` now also hooks Gran Turismo 3 A-spec USA 1.10 (PBPX-95503), recognised by its link code in memory. GT3 runs its own frame exchange on Sony's i.LINK driver instead of a socket stack, so it gets its own shim (`research/gt3/`): the three `pdi1394_exchange` calls of the link thread and the message send call go to a 1.3 KiB shim at 0x000C0000; only the link thread waits for the peer's frame (woken by GT3's own alarm), the main loop never blocks, and received lobby messages go to the game's own EE server. The host moves frames and messages and writes the bus status, so Console IDs 1 and 2 follow the port order. GT3 can be hooked any time outside a linked race, so there is no code 1. Linux live (stock PCSX2 2.9.129): both hooked, lobby linked, a Super Speedway race with both cars driving and staying linked for 2,065 exchanges with 0 dropped, and pause/continue from one console paused and resumed both. Windows, full races and quitting mid-race are pending. See [GT3 native i.LINK](docs/games/gran-turismo-3/gt3-native-ilink.md).

---

# Native PS2 Time Crisis II and Time Crisis 3 link (experimental) — 2026-12-10

`START_NATIVE.cmd` now also hooks retail Time Crisis II (SLUS-20219) and Time Crisis 3 (SLUS-20645) as each disc boots, recognised by their code in memory. Both use the same nmILsock wrapper as arcade TC3, so they reuse the shared i.LINK shim (batched send, wake without BIOS alarms) and router: nine socket calls go to the shim, the host only moves datagrams, and the port order gives the i.LINK node (28011 player 1, 28012 player 2), so the relay's node patch and the `.protocol` files are not used. A late hook prints `PINE.LINK CONNECT FAILED. HARD RESET GAME TO TRY AGAIN. (CODE n)`. Linux live (stock PCSX2 2.9.129): both TC2 discs hooked at boot, LINK with opposite sides, linked Story to STAGE 1; then TC3 on the same PiNE.LINK run, LINK and linked Story start; 0 datagrams dropped. Windows, combat and JP TC3 (not pinned) are pending. See [PS2 TC2/TC3 native i.LINK](docs/games/time-crisis/tc-ps2-native-ilink.md).

---

# Native Time Crisis 3 arcade link (experimental) — 2026-12-10

`START_NATIVE.cmd` now also hooks arcade Time Crisis 3 (NM00012 JP, EX, US) as it boots, from `boot.elf` or `TC3LOAD`; `START_TC3_NATIVE.cmd` is the dedicated launcher. It reuses the RRV i.LINK socket shim and router: nine nmILsock calls go to the shim, the host only moves datagrams, and the cabinet index is the i.LINK node, so no node patch is needed. Player 2's emulator still needs "Link as 2P"; PiNE.LINK prints a hint if a side or the CABINET setting is wrong. The shared shim gains a batched send (TC3's 0x730) and a wake mode without BIOS alarms (TC3 patches the kernel's alarm code and stalls with them); RRV keeps its alarm wake. Linux live (EX pair): hooked at boot, linked attract, LINK PLAY, tutorial and AREA 1 combat with both players firing, in step, FPS = VPS; restarting PiNE.LINK re-adopted both. Windows, `boot.elf` and JP/US live runs are pending. See [TC3 native i.LINK](docs/games/time-crisis/tc3-native-ilink.md).

---

# Cobra readers in the shared native launcher (experimental)

`START_NATIVE.cmd` enables Cobra EX/JP card readers and print capture by default, starting each independently on the existing pinned native PINE connection. Saved card inventory and selector are unchanged. `--no-readers` retains socket-only attachment; TC4 and RRV are unaffected. Offline tests cover staggered model startup and cleanup. Live automatic-attach reader qualification remains pending. See [Cobra attach flow](docs/games/cobra/cobra-native-attach.md#cobra-card-readers-and-printing).

---

# Shared native launcher adds Ridge Racer V (experimental) — 2026-12-10

`START_NATIVE.cmd` now detects RRV in addition to Cobra and TC4. It uses the existing RRV in-memory shim and router, retains independent cabinet reconnection and refuses mixed games or revisions before installing the second hook. The dedicated `START_RRV_NATIVE.cmd` remains available. Use matching RRV revisions and distinct PCB IDs. Shared-launcher integration is covered by offline regression tests; Windows and live shared-launcher gameplay qualification are pending. See [RRV native i.LINK](docs/games/ridge-racer-v/rrv-native-ilink.md).

---

# Start PiNE.LINK first for Cobra and TC4 (experimental) — 2026-12-10

`START_NATIVE.cmd` (repository root): start it, then start both emulators and the same supported game normally. PiNE.LINK hooks each game while it boots, with no paused start and no key presses, and runs the native link once both are up; the first cabinet runs on its own until the other boots. A game reached too late gets `PINE.LINK CONNECT FAILED. CLOSE AND RESTART GAME TO TRY AGAIN. (CODE n)` and is hooked when restarted. Linux evidence: linked at 60 FPS when started together, 30 s apart and 2 minutes apart; late start, and closing and restarting both emulators, recover. TC4 uses the same flow, including setups that boot `boot.elf`; supplied Linux tests linked at 60 FPS together and a minute apart. Card readers and Windows live testing are not done yet. See [Cobra attach flow](docs/games/cobra/cobra-native-attach.md).

---

# Native TC4 link at full frame rate — 2026-12-10

The native TC4 link (`TEST_TC4_NATIVE.cmd`) now uses a non-blocking completion build by default, the same design as Cobra: sends and buffered receives finish inside the game without waiting for the PINE host. Linux evidence: linked attract, co-op selection, the weapon tutorial and the opening cinematic at 57–61 FPS (the polling build ran at about 20, or 32 with a 1 ms receive timeout), and prologue co-op combat with shared enemy state and no dropped packets. Combat ran at 25–33 FPS on the 4-core test machine, which reaches only 38–49 FPS in the same scene with the link off. Windows live testing is pending. `TC4_RPC_COMPLETION=poll` selects the older build, which keeps the 1 ms receive timeout default. See [TC4 non-blocking completion](docs/games/time-crisis/tc4-nonblocking-completion.md).

---

# Native Cobra link at full frame rate — 2026-12-09

The native Cobra link (`TEST_COBRA_NATIVE.cmd`, `TEST_COBRA_NATIVE_JP.cmd`) now uses a non-blocking completion build by default. Sends and buffered receives complete inside the game without waiting for the PINE host, which fixes the drop from 60 to 30 FPS: each host round trip used to cost a whole vblank because PCSX2 races through idle emulated time and then waits for vsync. Linux evidence: EX and JP pairs linked at 58–60 FPS in attract mode, and both played from coin-up through the Psycho-Shot tutorial, the opening cinematic and Area 1 combat with no crash or stall. Windows live testing is pending. The blocking and polling builds remain available with `PINE_COBRA_NATIVE_COMPLETION=blocking` or `poll`. The native TC4 cmd now sets a 1 ms receive timeout (about 20 to 32 FPS); TC4 does not have the non-blocking build yet. See [Cobra non-blocking completion](docs/games/cobra/cobra-nonblocking-completion.md).

---

# GT3 links without a compiled helper — 2026-12-04

GT3 USA 1.10 now pairs through the normal hub like TC2/TC3, on Linux and Windows, using only PINE memory reads and writes (`gt3-pine-relay-v1`, schema 7 profile). The only code write is one PFIS reply-size immediate at four call sites while a race runs; it is verified, read back and restored. The managed installer route (32 KiB compiled EE adapter, `[PiNE.GT3]`, `--gt3`, `--gt3-hub`, `adapters/gt3`, `research/gt3`) has been removed; an old `[PiNE.GT3]` INI section is ignored. Live evidence so far: Linux, lobby into a two-car race. Full races, quitting from either side, Windows and more than two consoles are not yet qualified. Earlier GT3 notes below refer to the retired route. See [GT3 PINE relay](docs/games/gran-turismo-3/gt3-pine-relay.md).

---

# GT3 experimental node-capacity expansion — 2026-11-28

The managed launcher and profile accept two to eight explicitly selected disposable local PCSX2 instances. The local research snapshot passed 324 offline tests, including every node count and last-peer failure containment. Prior live qualification is unchanged: two managed consoles, historical three-console modified-core research, no eight-console live qualification. Fixed session membership; live hot-plug and arbitrary endpoint attachment remain unsupported. See [tester guide](docs/games/gran-turismo-3/gt3-pine-relay.md) and [persistent hub roadmap](docs/games/gran-turismo-3/gt3-pine-relay.md).

---

# GT3 provisional community-testing support — 2026-11-28

GT3 USA 1.10 is now listed as experimental managed-only support on main. Original ISO, stock Linux PCSX2, two local disposable emulator processes. The managed installer demonstrated linked driving and a subsequent two-driver race start; no complete race/results or graceful shutdown qualification. The public `--gt3-managed` wrapper and schema-4 profile are new and have passed targeted offline tests in the research checkout; integrated-main regression/CI and live wrapper qualification remain outstanding. See [tester guide](docs/games/gran-turismo-3/gt3-pine-relay.md) and live evidence. Existing v0.3.2 release version remains unchanged.

---

**Combat qualification update:** the unchanged SS2 RC1 build has now demonstrated an independent local 200-point enemy elimination and a native remote PARTNER'S SHOT event, with corresponding remote target indicators disappearing. This is initial combat smoke evidence, not definitive remote death or general damage synchronization qualification. See RC1 qualification. Experimental Linux release status is unchanged.

# SS2 experimental RC1 — 2026-11-27

Silent Scope 2 USA support is prepared for controlled local Linux testing. See the [tester guide](docs/games/silent-scope-2/ss2-experimental-testing.md). The full repository regression suite passed on Linux (159 tests), all four retail profiles validate, and repeated live discovery and clean queue drain were demonstrated. Matching Story and Duel entry were demonstrated previously; completed matches, shared scoring and mission transitions remain unqualified. Windows live testing remains pending. This is not a stable release, and the underlying v0.3.2 runtime version is unchanged.

---

Historical release notes follow.

# PiNE.LINK v0.3.2 — persistent IPC transport testing snapshot (2026-11-27)

Experimental source distribution for Python 3.10+ and stock PCSX2. This snapshot is intended for functional multiplayer testing, not a claim of hardware-accurate i.LINK emulation.

## Changes since v0.3.1
- Fix excessive TCP connection churn by reusing one persistent PINE socket per endpoint (TCP and Unix-domain sockets).
- Serialize each request/reply exchange per endpoint; enable TCP_NODELAY on TCP; invalidate sockets after failed exchanges without retrying the failed operation.
- Close both sockets after supervisor/session cleanup. A later explicit operation may reconnect for discovery or guarded restoration.
- No changes to TC3 regional addresses, packet framing, node patch, relay timing or protocol selection.
- User report: v0.3.1 detected both Windows VMs and published packets before WinError 10048, with unconfirmed restoration. Ephemeral-port exhaustion is the leading hypothesis, not independently proven. Restart both emulators and close other PINE tools before testing this snapshot.

## Included
- US Time Crisis 3 (SLUS-20645 / 7290669C / 1.00) and experimental Japanese Time Crisis 3 (SLPS-25290 / 7281FD94 / 1.00).
- Shared two-console EE relay, verified virtual node binding and restoration, strict runtime protocol discovery.
- Japanese regional comparison and regression tests. Optional research diagnostics remain deferred.

## Windows quick test
1. Extract the entire ZIP to a folder. Install Python 3.10 or newer if needed. No pip dependencies.
2. Start two independent PCSX2 instances with separate configuration directories and distinct PINE slots 28011 and 28012. Enable PINE on both. Use the same supported retail revision on both consoles; do not mix US and JP.
3. Open PowerShell in the extracted folder (the one containing pine_link.py).
4. Run `python pine_link.py --list-protocols` (or use `py -3` in place of `python`). Expect two valid profiles.
5. Run `python pine_link.py 28011 28012`. Navigate both games to Arcade mode. Wait for LINK to become selectable, select LINK on both, then select Story Mode on the first console.
6. Stop PiNE.LINK with Ctrl+C before closing, resetting, switching games or loading save states in either emulator. Restart both VMs if restoration cannot be confirmed.

## Testing targets
Check LINK discovery, synchronized gameplay, scoring and continues, area/stage transitions, completion and clean disconnection. Record the PCSX2 version, game serial/CRC, observed problem, area and console output. To retain the existing console output on Windows, PowerShell supports `python -u pine_link.py 28011 28012 2>&1 | Tee-Object -FilePath tc3-session.log`. This is shell logging, not a new PiNE.LINK option.

## Evidence and limitations
- US earlier relay: cooperative combat and assisted area transition; current build has not been requalified in extended US gameplay.
- JP: live packet and node assignment verification; 35-second Linux two-console relay test, 3487 published groups, both reached readiness 3 and LINK became selectable; linked combat and transitions not yet qualified. See [comparison report](docs/games/time-crisis/tc3-japan-comparison.md).
- Snapshot check: both protocol profiles listed successfully; seven tests passed (three existing Japanese profile tests and four new persistent transport tests). Linux localhost TCP stub: 4000 concurrent read exchanges across eight worker threads used one accepted connection; tested close/reconnect, invalid/truncated/rejected replies, and no replay of a write whose reply was lost. The other existing 41 tests were not rerun. No real Windows or live emulator session was run for this transport patch.
- Windows live transport, full campaign, cross-region sessions, and SLPS-25289 bundle revision remain unqualified. Do not expose PINE to a network. Packet sampling races and repeated samples remain possible.
- No game assets, game binaries, BIOS, emulator, Python runtime or proprietary packet dumps included.

The transport implementation changes; the game-layer relay logic and protocol profiles are unchanged.
