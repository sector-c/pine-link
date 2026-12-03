# GT3 reconstructed no-pause cold boot and dual-console live qualification — 2026-12-02

## Result

**Passed:** reconstructed permanent CORE gate survives cold boot; two fresh owned stock PCSX2 guests execute the reconstructed native 13-site guest transaction without any pause input, reach status 2 and native worker readiness, and complete 281/281 original PFIM RPCs. Both real i.LINK Battle Settings screens are visible with complementary Console IDs 2 and 1.

**Not tested/passed:** racing PFIS with this newly reconstructed package, completed race, repeated race, normal startup integration, arbitrary-time activation, or graceful shutdown with hooked guests.

## Environment and byte provenance

Stock PCSX2 2.9.129 extracted from user-supplied tools archive; original complete 3,878,649,856-byte GT3 USA v1.10 disc verified SHA-256 `0946bb943a766d0afe057fbff5aa96132b16a797f3e3edc985a3b6d2f3afee0e`; original BIOS verified SHA-256 `f4c948e61a291d4b3f92a141e550cf8357204287a31ff784caccbedaef910c9d`. Original game identity PBPX-95503 / 8AA991B0 / 1.10. Independent XDG profiles, private Unix PINE sockets and Xvfb displays, software renderer, no save-state or game ISO changes. No BIOS, ISO, or original code binary committed.

The 88-byte boot candidate (SHA-256 `fb69f2c4740480daa30958e2a59afb127bac9e1f12ac146c53f952ed30947508`) uses the zero-filled 120-byte alignment gap in the loaded boot segment. An aligned static scan found no direct branches or literal pointers into that gap or the existing 52-byte boot cave; indirect references remain unqualified. Gate table copied at original boot handoff, with the reserved arena aligned and the original dispatch delay slot preserved. 31 isolated per-game patch lines applied by PCSX2. The 32-byte gate candidate SHA-256 is `9790add573e0336a00935959646a14ef71ade3dc54f79191de2d7ba82cae52d6`.

The new full adapter + transaction is 2,468 bytes, SHA-256 `d8b4d43029b11f30d64aa49b0f309344aa0c988ad45fb9ab503aced00e79baee`. This is NOT the lost historical full payload. The underlying adapter still matches the earlier 1,792-byte aligned build. The new boot, gate and transaction source are versioned separately.

## Single guest: unarmed fallback

Cold boot established the expected aligned 32 KiB reservation, eight exact gate words and zero readiness/status. PINE remained running (VM state 0) and read-only during the fallback observation. All fourteen original inventory words (thirteen planned plus preserved early binding) remained original before and after i.LINK selection. The game returned to the Arcade menu and accepted an Up input afterward (Load Garage highlighted). The original process exited on SIGTERM. This is live behavioral evidence consistent with stock fallback, not a direct trace of the gate instruction pointer or exhaustive proof of the storage gap.

## Two fresh guests: armed installation

Both guests staged the exact same new payload at t=143.588/143.595 s after two stable preflight observations, including the whole zero-filled reserved range, original idle driver and original hook inventory. Socket peer PIDs were checked against the exact launched Popen handles. The harness wrote only the reserved payload and readiness words, read them back, then attached the recovered host at t=143.601 with zero preinstalled peers. No input issued between arming and successful attachment. Temporary Python import compatibility modules supplied the new actual compiled candidate and gate constants to the original archived host; they are not simulated guest memory and do not claim recovery of the original missing modules.

After the first i.LINK selection, t=157.55 status was 2/2, complete inventory validated by the recovered host. t=159.081: both workers ready, four original PFIM requests/completions, seven callbacks. A second selection was sent at t=168.839; final t=174.979 checkpoint:

| Counter | Peer 0 | Peer 1 |
|---|---:|---:|
| PFIM requests/completions | 140/140 | 141/141 |
| PFIS requests/completions | 0/0 | 0/0 |
| Callback acknowledgements | 142 | 140 |
| Pending callbacks | 0 | 0 |
| In-flight callbacks | 1 | 1 |

281/281 aggregate requests/completions, 284 callback publications, topology generation 2, 570 host polls; status 2/2, workers ready true/true, no reported fatal or close error. Both final screenshots show original i.LINK Battle Settings with complementary Console IDs. No proof of selecting Compete, race HUD, race results, or any PFIS frame for this new implementation.

The short runner deadline ended the test. Both processes began shutdown but did not exit within the per-process five-second grace periods; both were killed and reaped before the host closed (t=185.171, exitcodes -9/-9). No hot detach or live arena free, and no reported cgroup OOM kill. This is verified disposal, not graceful emulator shutdown.

## Evidence and remaining work

Complete evidence package `gt3-reconstructed-no-pause-live-20261202.zip` SHA-256 `0ab15ddc268bffa554ac7fb454ddb14869445ba20d1dadd97c1050172f90c899` includes original run trace SHA-256 `76afe2823e8fa682419a0ba937f2387d5a72dc2f2dbe1b98b072499e2deb5969`, exact runner SHA-256 `e97b4f902bdfdcdf4ee7d8ec6c679f9a6db7fb15a6166cd2d248320aa6854911`, local boot assembly, generated patch, screenshots, logs and source snapshots. CRC verified. The initial setup wizard attempt was stopped before starting the actual game and the isolated INI location corrected. Controller timing caused a title/attract-mode detour, corrected before staging. No pause input was issued, though PCSX2 internally pauses at shutdown.

Re-run all focused offline tests, integrate a parameterized and owner-guarded staging/boot package rather than the hardcoded trial runner, qualify a dual-console PFIS race with both competitors, and improve normal teardown. Gate placement and cache requests are now corroborated by real native PFIM execution on both guests; this does not prove cache visibility for every other hook or every execution schedule. In particular the proposed modeled host-attached latch is not a verified guest-side interlock: the isolated harness withheld controller inputs until attachment. Production admission and early-input/attachment races need explicit treatment.

Main and existing pause-gated mode unchanged. Keep the experimental route separate until additional qualification.
