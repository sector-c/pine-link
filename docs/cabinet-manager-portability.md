# Cabinet Manager: portable path resolution

The default preparation output and launch group are `pine_cabinets` beside
the Python script, not the process working directory. Explicit --output and
--group still work. Explicit relative CLI paths use the current working
directory. When --evidence is omitted, the launcher creates a unique
pine_evidence_* directory beside the script; explicit relative evidence
paths retain their current-working-directory meaning.

## Schema 2 groups

New preparation records cabinet directory, executable and manifest paths
relative to the group. The CHD reference is relative to the group when both
are on the same volume and absolute otherwise. Template manifests store
media relative to their own pine_game directory where possible. The original
CHD is never copied or modified. The entire CHD is hashed during preparation.

At launch the current media is resolved and SHA-256 checked before process
creation. The launcher generates exclusive, uniquely named
pine_launch_<token>.acgame files beside each generated cabinet template with
an absolute media path for the emulator. They retain the existing private
SRAM, boot ELF and dongle paths. The template and source library are not
rewritten; these small launch files are retained for evidence. Subsequent
preflight checks verify the generated manifest content and media file stamp.
No automatic search of disks or selection by filename.

Move the application and game library together with their relative layout
unchanged and use the same commands. If the CHD path or drive letter changed
independently, specify its new location explicitly, for example:

    python cabinet_launch.py --cbrload "E:/Research/CBRLOAD-1" --media "E:/Arcade/NM00021/cbr1-ha.chd" --evidence "./pine_readiness_02" --confirm-experimental-launch

The supplied CHD must match the original full-file SHA-256; this is a
per-launch override, not a persistent rebinding of the templates. A missing
media path fails with a diagnostic rather than choosing another file. The
CBRLOAD path remains explicit and must match the selected revision. Reading
the whole CHD for verification adds startup I/O, especially on slow drives.

## Compatibility and limitations

Schema 1 groups still work at their original paths, but their metadata lacks
a media digest and cannot use the relocation override. Prepare a new group
for schema 2; the tool never converts or deletes an old group automatically.
Keep any existing SRAM and cabinet data. Stop both emulators before moving
a group. Do not move a group with an outstanding run marker. Windows private
DACL, local-filesystem, ownership and readiness checks remain in effect.
Moving to another PC/account or a filesystem without the required ACL and
file-identity semantics may require fresh native provisioning. The experimental
[copy-only migration workflow](cabinet-manager-migration.md) provisions a new
group from a stopped trusted schema-2 snapshot, without changing the source.
Cross-PC qualification remains pending. No changes to existing relay engines.

Schema 3 additionally supports separate or embedded compatible CHDs. See
[media layouts and GT3 integration](cabinet-manager-storage-and-gt3.md).

Default generated cabinet and evidence directories are ignored by Git. If
choosing a different custom output location, ensure generated assets are
excluded from version control. Never distribute the generated game assets.

## Verification

29 focused Linux tests passed on the checked-out Cabinet Manager files:
the 25 original tests plus relocation of group and library, explicit media
override/wrong hash/tampered generated manifest refusal, schema 1
compatibility, and a test of script-relative defaults from another working
directory. Generated cabinet INIs also discard stale window geometry and
window state while retaining supported input settings. The tests use synthetic CHD/SRAM assets and mocked Windows
orchestration. Native Windows drive-letter changes, concurrent media opens,
actual emulator boot, persistence and full repository regression remain
unqualified. Windows same-volume relative and cross-drive fallback follow
Python os.path.relpath behavior, not a native runtime test.
