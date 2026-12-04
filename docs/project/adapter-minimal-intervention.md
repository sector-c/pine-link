# Adapter minimal-intervention policy

PiNE.LINK is a local networking adapter for original games running in
supported stock PCSX2/PCSX2x6 builds. Its normal operation should not
depend on modified game media or replacement game content.

## Host files and emulator configuration

- Prefer existing independent emulator profiles over copying profiles.
- Share immutable game media and emulator binaries when the exact emulator
  supports this safely. Do not duplicate immutable assets merely for
  convenience. Shared BIOS/media path support must be verified separately
  from writable-file isolation.
- Separate only state which is actually writable or cabinet-specific:
  native emulator configuration where necessary, memory cards, NVRAM,
  SRAM, writable dongles, and runtime files.
- If provisioning is required, copy the minimum known necessary state.
  Full template copies remain an explicit compatibility/qualification
  fallback, not the desired everyday default.
- Preserve user data and native cabinet identity, calibration, language,
  game progression and other persistent settings. Do not silently reset,
  normalize or rewrite them to make a relay attach.
- PINE endpoint settings and isolated runtime directories are host-side
  adapter configuration, not guest content patches. Prefer existing
  working settings and request explicit authorization before changing
  user-owned configuration. No automatic rewriting of registered profiles.

## Guest memory and game-content policy

Normal operation must prefer the game's existing native networking
mechanisms: transfer the required packets, reproduce transport state and
timing, and preserve native protocol semantics. Reading exact game
fingerprints and observing state is not a patch.

- No automatic modification of ISO, CHD, ELF, ROM, BIOS, arcade manifest
  content, SRAM defaults, dongles, or game executables on disk as a
  condition of using PiNE.LINK.
- Do not use unrelated gameplay modifications, unlocks, forced cabinet
  identity changes, language patches, or artificial progression as
  substitutes for correct native networking and initialization.
- Writes outside the directly identified networking structures are
  exceptional, not categorically forbidden. For example, GT3's managed
  networking installation may need ancillary runtime state even where
  the original i.LINK interface does not directly access it.
- Such an exception must have exact supported revision/fingerprint
  evidence, a documented causal relationship to successful native
  networking, an explanation of why a less invasive method is inadequate,
  the smallest necessary write scope, and validation of expected original
  state. Use an explicit supported protocol/session path; never generalize
  a known address across revisions.
- Where possible, scope changes to the connected session and restore
  session-owned temporary modifications on confirmed detach. If restoration
  or state verification is uncertain, stop and require safe recovery
  rather than continuing to modify the game. Do not overwrite native
  persistent progress to simulate restoration.
- A hardware transport substitution and a temporary session-specific
  guest-memory change are distinct from patching the on-disk game.
  Record and test the former explicitly; keep the original assets intact.

This document sets the design direction; it does not assert that every
existing engine already satisfies each requirement. Existing GT3, Cobra
and retail engine interventions should be audited against their retained
research and exact-revision evidence before removal, expansion, or
classification as necessary. Do not remove a proven required intervention
merely because it is not in a native packet buffer. No production relay
capability or existing engine implementation is changed by this policy.
