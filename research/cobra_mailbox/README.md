# Cobra scheduler mailbox experiment (not a released transport)

This handwritten adapter replaces the original 0x120-byte network scheduler in a private, disposable copy of the known JP or EX CBRLOAD ELF. It runs only on the emulated EE CPU thread. It does not emulate the missing physical network adapter. No retail game code, binary patch, dongle, CHD, or SRAM is distributed here. Do not enable this adapter in the normal PiNE.LINK registry.

The experiment separates the guest's active game-layer buffers from transport staging. The host and guest own different publication and acknowledgement words; a writer waits for the previous publication's acknowledgement before reusing its staging buffer. The guest copies inbound staging into the active RX buffer during the original scheduler call, before the game's receiver runs. The scheduler also substitutes the role flag and signals delivery. This is an alternative transport, not a repair of the original NETCNFIF/INET path.

A stock 0.2.22 JP experiment on two cold-boot disposable dongle/SRAM copies demonstrated this approach. It is not yet qualified for reset, save-state, disconnect, stale mailbox, arbitrary frame-rate skew, loss, prolonged sessions, or gameplay. The current cookie is single-session only; restarting both emulators is required. The code relies on the observed scheduling order and aligned-word visibility. Review those assumptions before any production integration. The two staging buffers and control area are reused original networking storage; verify no other guest users exist through all gameplay paths.

See the review report for exact observed results. Do not apply or distribute modified game files as a release.

## Review reproduction notes

The original scheduler region and built adapter are pinned by SHA-256 in `prepare_dongle.py`. Assemble the handwritten source using LLVM clang targeting `mipsel-none-elf`, MIPS III, ABI32, non-PIC, non-ABICALLS, `DELTA=0x200` for JP or `DELTA=0` for EX. Extract only `.text` with llvm-objcopy. The offline preparation module requires the owner-supplied CTA Research inventory helper and original verified dongle; it creates a new exclusive output, verifies original page ECC and re-extracts CBRLOAD to verify the result. Both regenerated test copies matched the original private experiment output byte-for-byte.

The exact host module is imported explicitly by a private experiment harness. No default CLI, installer, or protocol profile selects it. Review the [checkpoint report](../../docs/COBRA_RELEASE_REVIEW_2026-11-27.md) before using these experiments. The JP simultaneous start test failed to enter co-op; the EX guarded host trial reached linked attract, not gameplay.
