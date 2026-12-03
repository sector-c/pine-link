# GT3 USA v1.10: live bootloader-memory lifetime observation (2026-12-01)

## Environment and identity
- PCSX2 AppImage v2.9.129, isolated XDG configuration, Xvfb, Linux x86-64; PINE enabled, slot 28011 (Unix socket `$XDG_RUNTIME_DIR/pcsx2.sock`).
- Original GT3 USA v1.10 (`PBPX_955.03`), log CRC `8AA991B0`, entry `0x01000008`.
- Boot ELF SHA256 `00a9bec4b54ff2557c3f362de935d4416456f6a979bcd15db94ca500720c7d3b`.
- Original decoded CORE image SHA256 `e7a00af1e924711e2441c9c0c00ad3a1f4b3f8b251cafac644a94d059abf3645`.
- The ISO file used in this temporary run is **incomplete** (1,164,967,936 bytes; PVD advertises 3,878,649,856 bytes), so the run proves the observed **early-stage** behavior, not a complete game or i.LINK session.

## Read-only runtime observation
A standalone Python PINE client polled original instructions at 0x01000008 (boot entry), 0x01016F70 (boot-to-ExecPS2 wrapper), 0x00100008 (CORE entry), and 0x001152CC (CORE arcade i.LINK dispatch). All reads were observational; no memory writes or modified ELF executed.

| Wall-clock since launch | 0x01000008 boot entry | 0x01016F70 wrapper | 0x00100008 CORE entry | 0x001152CC i.LINK dispatch |
|---|---|---|---|---|
| 1.21 s | 00000000 | 00000000 | 00000000 | 00000000 |
| 1.61 s | 0401023c (matches original) | b0ffbd27 (matches original) | 00000000 | 00000000 |
| 4.21 s | 0401023c (matches) | b0ffbd27 (matches) | 3500023c (matches) | f053040c (matches) |
| 7.62 s | 00000000 | 00000000 | 3500023c (matches) | f053040c (matches) |

PINE returns little-endian byte order in this table. Exact observation times are polling samples, **not** an exact transition timestamp or CPU instruction trace. At 7.62 seconds, both tested boot code addresses were zero while both tested CORE addresses still matched their verified original binaries. This **rejects relying on the bootloader region as persistent guest code**.

## Independently verified original handoff
Disassembling the original boot ELF with llvm-objdump:
- `0x010005A4`: calls `0x010049C8` (CORE image loader).
- `0x01000650`: calls wrapper `0x01016F70`.
- `0x01016F98`: wrapper repeatedly invokes `0x0101B870`, syscall 0x0B, sixteen times.
- `0x01016FD0`: tail jump to `0x0101B830`, syscall 0x07 (`ExecPS2`).
- Boot ELF PT_LOAD: `[0x01000000, 0x0104DE94)`; verified CORE begins at `0x00100000`. Initial non-overlap is not a memory ownership guarantee.

## Interpretation and boundaries
- Strong claim: **the original bootloader code is cleared during early execution in this emulator run**.
- Not yet established: the exact routine responsible for clearing it, whether clearing occurs within ExecPS2 or later CORE initialization, whether a different address could be allocated for persistent code, and executable JIT/cache coherency.
- Next viable architecture must either reserve a **provably owned** guest range that survives transition and remains allocated, or install the adapter at a later game-owned boundary without relying on bootloader memory. A live readback alone is not allocator ownership.
- Keep PR research-only and relay/main untouched until the replacement region and execution behavior pass runtime testing.

## Independent cold-boot repeat
A second fresh PCSX2 invocation with identical original images and the same read-only PINE monitor reproduced the result:
- 1.61 s: original boot instructions present, CORE not yet loaded.
- 4.21 s: original boot and CORE instructions both present.
- 7.82 s: both sampled boot addresses zero; both sampled CORE instructions still match originals.

The close timings are wall-clock polling observations under similar emulator conditions, not proof of the exact code responsible for clearing memory. The probe is now in `research/gt3/execps2_lifetime_probe.py` on this branch.
