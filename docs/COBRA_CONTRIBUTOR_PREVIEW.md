# Cobra contributor preview (experimental, not a playable release)
  
## Scope
The development branch is available for source review and controlled local experiments. Automatic arcade detection remains read-only. The historical EX paused relay demonstrated cooperative combat; JP has now demonstrated Story 1 Area 1 cooperative combat with independent scores 900/500. Neither revision has qualified uninterrupted real-time transport. Do not describe this branch as a drop-in multiplayer release.
  
## For reviewers
- Review the stock-scheduler FrameRelay first; the separate guest mailbox prototype is not the baseline.
- Use the user's own legally obtained game, BIOS, dongles and independent disposable emulator profiles; no game binaries, BIOS, private save states, or memory dumps belong in a public release.
- Current live reference: stock PCSX2X6 0.2.22 on Linux, separate local Unix PINE endpoints. Windows and LAN remain unqualified. Keep original files read-only and both VMs stopped while preparing separate SRAM copies.
- Run `python -m unittest discover -v` on the exact branch being reviewed. A test pass does not establish multiplayer gameplay.
- Use `python pine_link.py --cobra-prepare-pair --help` for the offline copy-only preparation command. Verify the generated manifest and install each output in its own profile.
- Use `python pine_link.py --arcade-probe --help` or `python cobra_observe.py --help` for read-only inspection. A matching executable and mode 3 are not gameplay acceptance.
- Advanced researchers can review the explicit FrameRelay interface and supply their own verified paused frame driver. It intentionally rejects unknown revisions, wrong roles, modified schedulers, and unexpected packet progress. The role initialization and frame driver are not automatic; do not enable an unsupported writable protocol or bypass a failing guard. Restore/restart both disposable VMs after ambiguous advance or publication.
- To independently check a captured reference trace, run `python tools/verify_cobra_trace.py path/to/exchanges.jsonl --revision jp` (or `ex`). The checker expects both source payloads and complete before/after/receipt records from a strict-role run. Keep raw traces private unless cleared for sharing; aggregate counts and redacted diagnostics are suitable for reports. The checker validates record consistency, not authenticity, actual frame lockstep or gameplay.
  
## Useful contributions
1. Reproduce native two-player selection on an original game revision with verified coin, GunCon2 A pedal and trigger input; document start order and service LINK status. 
2. Reproduce paired gameplay without restoring in the middle of the opening cinematic. Record distinct character views, timers and independent input response. Do not force selection or score fields.
3. Reproduce the successful JP pre-cinematic-to-combat reference and isolate the earlier black transition. Compare native receipts and actual game progression; mode 3/state 0x600 alone are insufficient.
4. Improve the host frame-advance mechanism without dropping native receipt verification, and only then qualify an uninterrupted transport.
  
Every report should identify the exact branch/commit, emulator version, game revision fingerprint, independent cabinet assignments, start/restore procedure, duration, observed game phase, actual inputs, packet acceptance, and first failure. Preserve evidence privately with hashes; publish reproducible source and aggregate results.
  
## Release gates
Before a playable release: reproducible independent JP and EX cooperative combat, full-area completion and scene transitions; a documented automatic setup; reliable real-time transport with safe ownership and fault recovery; latest-main reconciliation and full regression runs; Linux and Windows qualification. Until then the appropriate status is contributor review, not a release candidate. No merge or automatic writable registration is implied by this document.

## Latest JP positive control and optional local driver

[JP cooperative combat report](COBRA_JP_COOPERATIVE_COMBAT_2026-11-28.md): 1600 verified paired exchanges, independent scores 900/500, actual opposite player views and synchronized timers. The separate opt-in helper `python -m research.cobra_frame_session --help` uses the strict existing relay for two already-prepared paused VMs on distinct dedicated local X11 displays, with operator-configured F10 and explicit focused window IDs. Optional python-xlib is required only for this helper. It has unit-test and isolated X11 key-delivery evidence; the exact CLI has not been qualified in a live game. It does not initialize roles or start VMs, does not provide real-time playback, and must not be enabled by normal discovery. Never share private raw traces or checkpoints publicly. Use the successful reference report to reproduce the game phase.
