# SS2 experimental tester guide

Status: opt-in local experimental testing, not a qualified multiplayer release. Use disposable independent PCSX2 profiles and the original US retail game (SLUS-20243 / 6689682D / 1.00). Stock Linux PCSX2 2.9.129 has been exercised; Windows live play remains unqualified. Never expose PINE to a network.

## Before playing

1. Check out main (or the retained research/ss2-us-ilink branch). Run `python pine_link.py --list-protocols`. Expect four valid retail profiles, including ss2.u.protocol.
2. Launch two separate instances with distinct PINE endpoints and independent settings and memory cards. Configure controls separately in PCSX2. On each game's Options > System Settings > Link ID, set Player1 and Player2 respectively. Recheck after a fresh boot. A native duplicate-ID warning is a configuration failure, not proof of a relay failure.
3. With both games at the title or main menu and **no other PINE client connected**, run `python tools/ss2_preflight.py 28011 28012 --samples 20` on Windows, or substitute the two actual Unix socket paths on Linux. The tool performs bounded reads only. A ready result means exact identities/signatures, safe queue state and changing stable checksum-valid messages, not confirmed roles or gameplay synchronization. A constant message counter is normal at some menus. If not ready, check the menus, dismiss any emulator dialogs, verify endpoints, and retry.
4. Run `python pine_link.py 28011 28012 --seconds 180` (or actual socket paths); omit --seconds for a longer explicitly supervised test. Capture stdout to a log if possible. Wait for Selected protocol: ss2.u and ACTIVE. Stop before resetting either VM, loading a save state, or changing games. If exit status is nonzero after attachment or publication is uncertain, restart both VMs.

## Gameplay qualification matrix

Use matching selections on both screens. Record the actual selected mode and both native roles before confirming. Do not force game state or infer a shared mode from peer discovery.

| Test | Evidence needed |
|---|---|
| Discovery | Both show linked play available |
| Story | Both reach same mission, distinct native player perspectives |
| Independent controls | Operate one console at a time; record local and remote observations |
| Hits/score | Record both baseline and resulting on-screen hit/score totals after independent input from each player; no memory edits |
| Stage transition | Both complete the same mission and load the same next stage |
| Duel | Both select the same Duel mode, complete the match and agree on results |
| Teardown | Stop CLI, record exit and logs; run preflight only after CLI closes |
| Repeatability | Repeat from fresh boot with IDs verified |
| Windows | Repeat above with actual separate Windows PCSX2 instances |

A published group count is not proof of peer consumption or score synchronization. Report each result as pass, fail, or not tested. A divergent mode selection is a failed qualification attempt; do not continue as if it were a shared match.

For a report, include OS/PCSX2 version, game identity, profile/commit, PINE endpoints (redact private paths if desired), chosen roles/mode, both screenshots or observed values, preflight summary, CLI session counters and exit status. Do not distribute BIOS, disc images or raw game assets. The read-only tool does not record packet contents.

## Interruption and restart

Do not stop and restart PiNE.LINK in the middle of a match and assume that the two consoles remain synchronized. The games can continue advancing while the relay is absent. A resumed Forest Duel experiment showed differing round/timer state and did not establish matching results. Restart both emulators and reverify native Link IDs for a fresh match. Live testing with an intentionally suspended emulator verified a nonzero exit and no automatic reattachment; a separate fresh boot subsequently attached and drained normally. Seamless reconnection is not supported or qualified.

## RC1

The full Linux repository regression suite now passes (159 tests). See [RC1 qualification and release limits](ss2-release-candidate.md) before testing. Live Windows and completed linked matches remain unqualified.

## Controller configuration for combat tests

The earlier minimal keyboard configuration mapped only D-pad navigation, Cross, Circle and Start; it did not map left analog aiming. For the Linux headless test, the native PCSX2 DualShock 2 bindings LUp=W, LDown=S, LLeft=A, LRight=D, Cross=X, Circle=C, Start=Return and optional R1=F enabled aiming and firing. Configure these in the emulator's controller settings (or use a physical controller). Keep controls independent across VMs. The first successful one-sided firing test recorded a 200-point local elimination, remote PARTNER'S SHOT display and removal of corresponding target indicators; direct peer enemy death observation remains a follow-up test. Do not treat equal scores as required or inferred; record individual scores and the same enemy's state on both views.
