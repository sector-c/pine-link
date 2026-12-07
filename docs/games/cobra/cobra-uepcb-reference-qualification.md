# Cobra UE PCB reference qualification

2026-12-07. Static compatibility review, not a live qualification or a new PiNE.LINK runtime.

## Reference

PCSX2x6 PR #105 (https://github.com/PS2Homebrew-arcade/pcsx2x6/pull/105), head boostedmans-hub/pcsx2x6:netplay-uepcb at 743953a3905b4fe482cd62e72bd724015ea28880, was open and unmerged when inspected. The author reports Gundam two- and four-player matches. This is not evidence of Cobra gameplay compatibility.

## Device identification

The reference USB device descriptor presents Namco VID 0x0b9a, PID 0x0500. The original Cobra AN986 probe reads device descriptor VID/PID and searches a three-record device table. The matching Namco entry is present in all three saved stock EX IOP captures whose hashes are recorded in cobra-original-netdev-contract.md. The original AN986 module is byte-identical between EX and JP. This supports identification compatibility only; enumeration, attachment, endpoint transfers and readiness are unqualified.

## Lightgun integration

The reference VMManager.cpp change allows an explicit USB1 selection from [data] usb= for non-lightgun games. The lightgun branch still selects guncon2 on USB1, and USB2 is selected automatically for a second gun or left None. The local Cobra scratch profile used one gun and no second configured USB device. Earlier native IOP snapshots independently show one empty root port and one initialized gun (Namco VID 0x0b9a, PID 0x016a). Guest port numbering should not be assumed identical to emulator setting numbering.

A reference experiment must verify that the unused emulated USB port retains the UE PCB across cold boot while the gun remains operational. The unmodified reference PR may need a lightgun-specific configuration correction. Do not treat a failure to expose the device as a failure of the original INET stack.

## Other qualification risks

The reference also changes guest IOP state and code to address link readiness, broadcast classification and RX dispatch for its tested game. Its stated static IP pattern and compatibility patches are not qualified against Cobra. Consequently the full PR is not a hardware-only control; record which compatibility behaviors are active when comparing results. The fork's separate open PR #2 addresses short Ethernet frame padding, and PR #3 adds optional host network connectivity. Neither has been qualified for Cobra. For the initial two-cabinet reference trial, use only isolated same-host communication, not external network access.

## Next test

With a trusted locally supplied Linux build of the reference fork, verify gun and Ethernet enumeration first, original driver attachment and INET registration second, native interface readiness and original EE RPC completion third, then actual co-op selection and unskipped tutorial and combat. Compare with the current PiNE.LINK relay and EE replacement using the same game revision, complementary cabinet settings and separate private test profiles. Leave stock-PINE virtual-device feasibility as a separate research question.

## Validation and limitations

The existing isolated device model was rerun: 11/11 tests passed. That is not guest-device qualification. The reference Linux workflow run 28897086551 reported success, but its artifact query returned no files. Direct clone failed due to DNS; the reference executable and complete source tree were not available locally. No emulator run, guest modifications or runtime changes were performed in this checkpoint.
