# Cobra UE PCB reference framing audit

2026-12-07. Offline reference-device qualification; no change to PiNE.LINK's runtime. See cobra-uepcb-reference-qualification.md for the separate lightgun/IOP compatibility gates.

The supplied source ZIP for the upstream netplay-uepcb revision 743953a3905b4fe482cd62e72bd724015ea28880 contains pcsx2/USB/usb-eth/usb-uepcb.cpp with SHA-256 f806eb58ac647a4fa839c98cefe997e1c2debb77acdc1cc362b6f052d75356d0. The full emulator build remains blocked by unavailable development dependencies. An isolated C++ harness instead compiles the actual reference device's register, framing and USB handlers, with USB primitives, logging and peer send stubbed and the guest-memory compatibility block excluded. No network or VM is run.

## Native framing evidence

Original AN986 module hash and three EX snapshot hashes are those in cobra-original-netdev-contract.md. The EX and JP modules match byte-for-byte. The audit checked 32 selected control-flow instruction words per snapshot (96 total), accounting for the relocated jump.

- The TX callback accepts raw Ethernet lengths 60 through 1514 inclusive, prepends the two-byte length, and extends the USB transfer by one byte when prefix plus frame is a multiple of 64. The extra byte is not part of the Ethernet frame. The reference accumulator consumes only the prefix plus Ethernet frame and can leave that termination byte at the head of the next frame.
- The native receive completion rejects a transfer shorter than 68 bytes. Reference framing of a 42-byte incoming Ethernet frame produces only 52 USB bytes. Padding to the 60-byte Ethernet minimum yields 70 USB bytes.
- The reference device handles bulk IN and interrupt IN using the same receive queue. A synthetic interrupt request with an incoming frame queued consumes that frame and copies only a prefix. The proposed candidate isolates the interrupt status path. Actual Cobra interrupt polling is not established.

## Offline comparison

| Check | Original | Candidate |
| --- | --- | --- |
| Ordinary split USB TX | Pass | Pass |
| 62-byte frame + following frame | Fail | Pass |
| 126-byte frame + following max-length frame | Fail | Pass |
| Short RX padding | Fail | Pass |
| Ordinary RX framing | Pass | Pass |
| Interrupt/bulk isolation | Fail | Pass |
| Empty receive queue NAK | Pass | Pass |
| PHY discovery and link status | Pass | Pass |
| Complete native TX length sweep | 1432/1455 | 1455/1455 |

Original 4/9 tests passed, candidate 9/9 passed. Each length trial uses a fresh device state, original-driver-style USB segmentation, a synthetic nonzero termination byte if required, and a following ordinary frame. The candidate consumes the expected extra byte at aligned lengths, pads short received Ethernet frames before framing, and separates interrupt and bulk receive paths. These are reference-only changes: other games may not use the same termination convention and must be tested before generalizing. The interrupt response is retained from upstream, not newly validated hardware behavior.

## PHY follow-up

The original driver checks BMSR during initial discovery and sets its private link state on successful initial detection. A later branch skips a down-to-up recovery path when BMSR already reports link. This is reason to qualify original initialization with upstream guest-side fixes disabled rather than assume the later branch must be patched. The actual attachment and readiness transition remain unobserved.

The framing candidate applies cleanly with the earlier local opt-in lightgun and compatibility-switch patch; a combined patch was dry-run against the pristine source. No full emulator was built, no device was attached, no live gameplay was attempted, no stock-PINE execution path was established, and no upstream repository was modified. PiNE.LINK's existing relay remains unchanged.
