# PiNE.LINK SS2 experimental RC1

Qualification date: 2026-11-27 (Arizona). Runtime baseline: 4aa10b170b51d3227d5ba194330a0aacd57fcfdc. This is a release candidate for supervised local experimental testing, not a stable multiplayer certification. Existing v0.3.2 transport version is unchanged.

## Requirements and setup

- Python 3.10+; no third-party Python packages required by the relay.
- Two independent stock PCSX2 instances, each with separate configuration and memory cards, running the original USA Silent Scope 2: Dark Silhouette, SLUS-20243 / 6689682D / 1.00.
- Tested live with stock PCSX2 2.9.129 on Linux, using separate Unix-domain PINE sockets. Windows localhost TCP is an experimental target, not live-qualified.
- Configure complementary native Link IDs (Player1/Player2), and select the same mode on both screens. Use disposable profiles and close other PINE clients. Do not expose PINE to the network.

From the repository or the source bundle, run:
```sh
python pine_link.py --list-protocols
python -m unittest discover -v
python tools/ss2_preflight.py /path/to/first/pcsx2.sock /path/to/second/pcsx2.sock --samples 20
python pine_link.py /path/to/first/pcsx2.sock /path/to/second/pcsx2.sock
```
On Windows, substitute the two local PINE slots (e.g. 28011 28012) for the socket paths; live Windows behavior remains unqualified. Stop the relay before resetting, loading save states, or closing either VM. If a publication is uncertain or the relay is interrupted during a match, restart both VMs. Do not assume a resumed match is synchronized. See [tester guide](ss2-experimental-testing.md).

## Acceptance evidence

| Gate | Result |
|---|---|
| Full repository unit and integration suite on Linux | PASS: 159/159, all committed test modules and imported code reconstructed and checked against Git blob hashes |
| Retail profile registry | PASS: 4 valid, 0 rejected |
| Automatic detection and cold boot | PASS: repeated prior stock PCSX2 CLI tests |
| Linked Story entry | PASS: prior scratch relay gameplay entry |
| Matching Forest Duel entry | PASS: prior ordinary CLI test |
| Sustained menu transport and clean stop | PASS: latest CLI run, 6,116 A-to-B and 6,105 B-to-A publications; 19/13 invalid snapshots rejected; both queues empty afterward |
| Unresponsive peer / fresh restart | PASS: earlier deliberate suspension, exit status 1, no auto-reattach, fresh boot successful |
| Shared hits, damage and score | NOT QUALIFIED |
| Complete Duel match with agreeing results | NOT QUALIFIED |
| Complete linked mission and stage transition | NOT QUALIFIED |
| Live Windows PCSX2 | NOT QUALIFIED |
| Seamless reconnection, network play and frame-accurate synchronization | NOT SUPPORTED / NOT QUALIFIED |

Latest live test used the previously booted independent Linux VMs. Both title screens displayed LINKED PLAY AVAILABLE. Attempted headless controller input did not reliably advance both menus; no new combat or match completion claim. Post-stop preflight found 20/20 and 19/20 stable valid samples (one unstable B sample), 20 and 19 distinct meaningful messages respectively, empty receive queues, and original instruction signatures. Publication totals do not establish packet consumption or gameplay correctness.

Earlier mode mismatch and post-interruption timing divergence remain recorded in the research report. The current runtime code was not changed for this RC; the new evidence closes the full software regression milestone, not the gameplay gates. CI workflow is present but no Actions result was available when checked. No game binaries, BIOS, emulator or raw game packets are included. Distribution is subject to the repository LICENSE.

## Release decision

**GO for controlled Linux experimental testing; NO-GO for stable multiplayer release.** Do not advertise full competitive or campaign support. Before promoting to stable, run an uninterrupted same-mode competitive match with independent inputs and agreeing scores, a full cooperative mission and transition, and a real Windows run if Windows support is to be claimed.

### Additional live Story continuity evidence

A follow-up uninterrupted stock Linux CLI session demonstrated matching Story mission start, full 50-second countdown to timeout, matching continue prompt, and resumed gameplay after separate Start inputs on both consoles. Sequential captures showed up to 0.35 s displayed countdown difference across approximately 68 seconds of game time. 13,767 groups published, nine invalid snapshots rejected, both receive queues drained. Scores remained zero; no confirmed hits, shared damage, successful mission completion or synchronized stage transition. This qualifies observed matching countdown/continue progression only, not frame lock or peer-driven continue. See the [research report](../../../reports/ss2-us-ilink.md).

### First live combat smoke test

Using the unchanged RC1 runtime and two freshly booted Linux instances, native analog stick keyboard bindings enabled normal aiming. Player 1 fired while Player 2 did not: Player 1 earned 200 points and an enemy fell; Player 2 displayed PARTNER'S SHOT over the corresponding boat and later its target indicators disappeared. Player 2's score remained zero. This confirms successful local combat and a remote shot event, with supporting but not definitive evidence of synchronized enemy death. Direct magnified remote death observation, repeatable damage/score synchronization, stage completion and Windows are still unqualified. The uninterrupted run published 19,556 groups, rejected eight invalid snapshots and drained both queues. No runtime change. See [research report](../../../reports/ss2-us-ilink.md).
