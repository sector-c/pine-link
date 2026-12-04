# PH-04B — Unified protocol identification

The opt-in persistent hub now uses the existing arcade_profiles.identify() detector for System 2x6 endpoints. No new fingerprints, address maps, executable patches or relay code were developed. arcade_profiles.py and arcade_discovery.py are unchanged. Cobra EX and JP may both report NM00021 with identical CRC/version metadata; shared selection therefore cannot use the metadata tuple alone.

## Identity and behavior

- Retail identities preserve the existing (serial, CRC, version) tuple API and registry behavior. Arcade observations use a distinct four-field key (arcade, serial, profile ID, profile ELF SHA-256). The digest identifies the existing profile; live discovery checks its original eight signature anchors, not a full executable hash.
- The Namco arcade namespace is reserved before retail lookup, even if a registry entry claims a matching raw metadata tuple. The existing detector performs read-only executable signature checks and before/after metadata validation. Unknown, ambiguous, or transitional fingerprints cannot select a protocol. Metadata or read transport failures invalidate the observation.
- Node snapshots expose observed_identity and identification_issue. Fingerprint loss, recovery, and EX/JP changes advance the observation generation even with unchanged PINE metadata. The VM/process and transport safeguards from PH-03 are retained. Same-process resets that do not change visible fingerprints or metadata are still not reliably observable.
- Retention, release grace, reset suppression, and protocol relations use observed identities. EX does not keep JP locked or suppress JP after reset. Retail lock retention when the profile is removed from the registry is unchanged. Losing confirmed fingerprint evidence counts as observed absence, not proof of process exit.
- Cobra choices are observation-only with a two-node declared capacity. An EX/JP mixed lease fails the selected-protocol check; even a matching pair cannot obtain a generic hub lease yet. Future explicit arcade admission must reuse arcade_discovery.select_arcade_pair() and its complementary cabinet-role ordering, with the existing cleanup and ownership safeguards. No automatic writes, native arcade observer session or arcade relay is introduced by this phase. Existing explicit arcade paths are unchanged.
- The built-in fingerprint profiles remain independent of the retail .protocol directory. A retail registry failure does not disable the known read-only arcade detector.

## Verification (2026-11-28)

Ten new focused tests passed on Python 3.13.5, including identical metadata/different fingerprints, deterministic selection, EX/JP manual switching and release grace, fingerprint loss and generation changes, unknown/ambiguous revision rejection, no retail fallback, metadata races, retail lock and cleanup preservation, and rejection of generic arcade leases. A real localhost TCP PINE stub pair accepted only metadata and read32 requests and switched from EX to JP on queued reset in the same hub process and transport epochs. The exact original arcade_profiles.py blob from main was used (b49d53f29983b7c5877304d77a730a93cc72c96e).

The reconstructed research checkout passed 371/371 tests (361 prior plus ten). It is not a complete current-main checkout and lacks later main-only SS2/Cobra integration tests. No live Cobra emulator, Windows run, native cabinet admission or multiplayer gameplay was attempted.

Next: PH-05 GT3 managed admission can proceed independently; integrate explicit arcade admission and native role checks in the later shared protocol migration.
