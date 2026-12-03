# GT3 automatic bootstrap: recovered archive inventory and reproducibility status

Date: 2026-12-02. Research PR #81, not production enablement. This index preserves the recovered experimental chain; no new live race was run during recovery. The uploaded archives are the provenance for the historical results below.

## Sources

| Archive | SHA-256 |
|---|---|
| gt3-automatic-boot-research-evidence(1).zip | 23e5642b0291ba6c4d62e36925efd2757d9b1accfb90b025e8a94979982ef1c2 |
| gt3-ilink-shim-execution-evidence(1).zip | beea24b55e4f61ab6c16f9a033456f156b5f772fada9d1e42b4946d56883adbc |
| gt3-aligned-adapter-integration-evidence(1).zip | 33266491cc257f20f80c32712a2e929f8875c27f55d6cdebb3e43ee5ff0c2c35 |

## Historical implementation stages

1. **Cold-boot reservation:** archived heap_base_boot_probe.py and install_marker_shim.py have checked-in research counterparts [experimental_boot_reservation.py](../research/gt3/experimental_boot_reservation.py) and [experimental_postinit_marker_shim.py](../research/gt3/experimental_postinit_marker_shim.py). The original live_success.json records 59 allocator blocks, heap base 0x004BAC10, size 0x01A453F0, zero errors. The bootloader cave is cleared after CORE startup, so bytes stored in the reserved payload region at handoff are not assumed to survive. See [first reservation report](gt3-automatic-boot-reservation-dormant-ilink-hook-20261202.md).
2. **Guest execution:** archive repeated_dispatch_probe.py and two-selection-result.json record two separate i.LINK menu selections producing the guest-written marker 0xDEADBEEF; shim_matches=true and marker_repeat_verified=true. The separate attestation.json explicitly has race_completed=false. This verifies a single guest shim, not general hot-JIT coherency. See [shim execution report](gt3-auto-boot-shim-executed-at-ilink-20261202.md).
3. **Aligned adapter:** the first reservation was 48 bytes short of the space needed after 64-byte alignment. Historical corrected ranges are shim [0x004B2C10,0x004B2C40), adapter [0x004B2C40,0x004BAC40), and allocator beginning at 0x004BAC40. Heap-start global value is 0x004BAC3C. The archived aligned-boot-live-audit.json records 60 blocks, 37 allocated, end 0x01F00000, zero errors. The offline manifest describes the existing 14-site late-PFIM adapter, 1792 code bytes, and SHA-256 fbec4403b9ca36e65d0d30b61a916134e5b03624da8dff0ba2d34caaa4b0373a. No live 14-site install was done in that experiment. See [aligned layout report](gt3-aligned-automatic-native-adapter-live-20261202.md).
4. **Later two-console research:** [automatic no-pause host qualification](gt3-two-console-automatic-no-pause-native-rpc-20261202.md) and [PFIS race-traffic report](gt3-no-pause-dual-pfis-race-traffic-and-steering-20261202.md) describe a subsequent guest-installed 13-hook configuration and 10,948 completed RPCs. These three newly supplied archives predate that configuration. A two-lap race finish remains unverified.

## Recovered source committed

- [automatic_adapter_plan.py](../research/gt3/automatic_adapter_plan.py): original offline planning logic recovered from the aligned archive; explicitly does not install anything or authorize a race. Retained separately from the existing automatic_adapter_bridge.py to preserve the earlier test interface and provenance.
- [test_gt3_automatic_adapter_plan.py](../tests/test_gt3_automatic_adapter_plan.py): recovered original regression suite.

Recovery test using supplied pine-link-main(17).zip plus exact archived planner and test source:

```sh
python -m unittest discover -s tests -p test_gt3_automatic_adapter_plan.py -v
```

Result: **6 passed, 1 skipped** (private original ELF/decoded CORE at hardcoded historical paths unavailable in this test). The previous archive's 27-pass/17-subtest count is historical, not a newly rerun suite. The source test still expects 1792 code bytes; if upstream build changes, investigate instead of silently changing the expected value.

## Raw evidence inventory

The following original evidence filenames and SHA-256 values allow comparison against the supplied archives. They are recorded here without committing private game media, firmware, emulator logs or screenshots.

| File | SHA-256 |
|---|---|
| heap_base_boot_probe.py | ae26b98ad128374125b0b62462a4fb3382e36c685e722e4c3384c273e14071e4 |
| install_marker_shim.py | d3d770d96af021fd30cba33c9761d46074ffa45e90a69b2a349894ca50a4da99 |
| probe_boot_reservation.py | 185596cf5862e5eafa58b1576bd726fdfeece5eb76588366b9ac39a3de48f262 |
| test_boot_pipeline.py | 4c228e5fe51785711bbe618f4e4e4f2de31def41eb563c99be72b62ea6ce7536 |
| live_success.json | 880ea70e787d2bd6d80765607049b18779db7a96d958354f9396f964876619d8 |
| marker_shim_install.json | 602028b4530c4767ccf1cb4bcde16de3658156c0b6aa92e2ba7d177f96a320d5 |
| repeated_dispatch_probe.py | aaeff9d1888504e74135ac1ce46cdd6405158eafd0518b74a5f1671eb4bd9f78 |
| two-selection-result.json | eba82916a18df0541c01efca1525f50bc4e96919bb1ed40a38872994ddfe95bf |
| aligned-boot-live-audit.json | 2a912eea3f33fb7dcab2f06259e49cbfc901a289888338710fbe6e01b0227e83 |
| automatic-adapter-manifest.json | 5522d58677117ed57bf6346fce0f9d745cef8c8fc349aca5ebf4aa1f20f6d89c |
| automatic_adapter_plan.py (archive original) | 74d20c307bdfe10a0679ae755e6822882485884b63fffa3ec3d06df2773450d8 |
| test_gt3_automatic_adapter_plan.py (archive original) | 07f70855aaaf491d2d8d31d5e82182f1890413d414a9de0f5e4d5b6a8b95322c |

## Missing implementation and permanent repository policy

The v6 runner recovered from the separate dual-no-pause evidence archive imports these files; **none of the three new archives contains them**:

- research/gt3/automatic_guest_hook_transaction.py
- research/gt3/permanent_core_gate_boot.py
- research/gt3/experimental_permanent_gate_stage.py
- permanent-gate-test.pnach

The older archive contains profile5/PCSX2/patches/8AA991B0.pnach, which is the original dormant-dispatch proof, **not** the later permanent-gate patch. Do not substitute it for the fail-closed gate. The earlier scheme is unsafe if I.LINK is entered before its payload exists. The 14-hook offline manifest also is not the later 13-hook guest installer.

Keep the successful research runner, host, complete dependencies, generated-patch recipe, tests, revision digests, bounded setup/teardown instructions, and trace qualification together in version control before treating the automatic route as reproducible. Retain private ISO/BIOS/CORE outside Git. No automatic enablement, no production/main relay modifications, and no two-lap completion claim from these archives.
