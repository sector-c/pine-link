# Experimental Cobra cabinet migration

This is a copy-only candidate for schema-2 and schema-3 Cobra Cabinet Manager groups, not a live migration or a legacy group converter. It does not modify the relay, GT3 launchers, original source files, original CHD, or existing source ACLs.

## Experimental procedure (native qualification still pending)

1. Close PiNE.LINK and both emulators. Verify clean disposal of the original group. Do not clear a pending run marker. Make a trusted offline snapshot of the complete group, then transfer that snapshot to the destination computer. The original remains your backup.
2. On the destination Windows machine, choose a new pine_ directory beneath a locally controlled parent on a filesystem supporting the existing private ACL and stable-identity requirements (NTFS recommended). Do not use a shared/untrusted parent, junction, or existing cabinet folder.
3. Supply the existing CBRLOAD and matching external CHD explicitly. The new media must match the stored SHA-256. For schema-3 groups, see [media layouts](cabinet-manager-storage-and-gt3.md) for separate external overrides or private embedded copies.

    python cabinet_migrate.py --source "D:/Transfer/pine_cabinets" --destination "E:/PiNE/pine_migrated" --cbrload "E:/Research/CBRLOAD-1" --media "E:/Arcade/cbr1-ha.chd" --confirm-offline-snapshot

The tool validates the source layout, rejects pending runs, links, ambiguous names, unknown top-level files and legacy metadata, rejects unexpected embedded CHD files, copies independent cabinet files without copying ACLs, verifies byte copies, and rewrites only the template CHD locators and group metadata. SRAM, BIOS sidecars, cards, existing INIs and other cabinet files are preserved. Old group/profile locks and generated per-run manifests remain in the source; they are not imported. A failed migration retains its destination with a pending marker; use a different fresh destination after investigating, never clear the marker just to launch.

The confirmation is an operator assertion, not an automatic guarantee that a snapshot was made after shutdown. Do not use a live group or untrusted backup. No attempt is made to take ownership of inaccessible source files or bypass destination permissions. The destination must pass the existing launcher preflight and native private-root checks. The original and the new group must not be used concurrently with the same PINE slots.

This does not qualify custom settings, plugins, game-specific overrides, alternate filesystems, concurrent CHD opens, actual gameplay, save/restart behavior or cross-PC/account moves. The destination metadata remains unqualified; run the normal experimental readiness and gameplay qualification separately. No proprietary files are included in tests.

## Qualification gates

- Synthetic copy, rejection and interrupted-copy regression tests on Linux and Windows.
- Native NTFS fresh ACL and file identities; source ACLs unchanged.
- Real cross-volume and cross-account snapshot, with an explicit relocated CHD.
- Two owned emulator processes reading the same CHD, complementary SRAM roles, linked gameplay, clean shutdown, changed SRAM/card state surviving restart.
- Repeat negative cases: inaccessible source, unsupported destination, outstanding run marker, wrong media, existing target and failed copy.

Integration into the development branch does not constitute public release qualification. Do not advertise native portability as qualified until the applicable tests and native evidence have been reviewed.
