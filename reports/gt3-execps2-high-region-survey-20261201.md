# GT3 v1.10: expanded read-only EE memory survey during ExecPS2 (2026-12-01)

## Environment
- PCSX2 2.9.129 with PINE on port 28011, isolated config and Xvfb.
- Original `PBPX_955.03` bootloader and original decoded CORE.GT3 image; original address signatures checked during sampling.
- Temporary ISO remains incomplete; this experiment covers the early boot-to-CORE transition, **not a complete game boot or race**.
- **No writes to EE RAM**: this was a Read32-only PINE poll.

## Sampling and stage detection
125 unique addresses: 32-KiB stride over `0x01000000..0x011FFFFF`, 256-KiB stride over `0x01200000..0x01FFFFFF`, plus boot and CORE signature addresses. One 32-bit word per address, not a continuous byte-for-byte sweep. Three events distinguished by original boot-entry and CORE-entry signatures.

| Stage | Sample time | All-zero sampled words | Boot at 0x01000008 | CORE at 0x00100008 |
|---|---:|---:|---|---|
| boot only | 1.66 s | 120 / 125 | `0401023c` | `00000000` |
| boot + CORE | 4.31 s | 57 / 125 | `0401023c` | `3500023c` |
| boot region cleared | 7.77 s | 123 / 125 | `00000000` | `3500023c` |

Addresses `0x01000000`, `0x01008000`, `0x01010000`, `0x01016F70`, and `0x01018000` contain original boot code during the earlier stages and zero in the last stage.

Strikingly, initially zero upper addresses transiently acquire data in the middle stage, then return to zero in the last stage. Examples:

| Address | At 1.66s | At 4.31s | At 7.77s |
|---|---|---|---|
| `0x01020000` | `00000000` | `2d202002` | `00000000` |
| `0x01040000` | `00000000` | `46494e44` | `00000000` |
| `0x01058000` | `00000000` | `39053340` | `00000000` |
| `0x01100000` | `00000000` | `a17dbdd8` | `00000000` |
| `0x01200000` | `00000000` | `05004014` | `00000000` |
| `0x01380000` | `00000000` | `68506167` | `00000000` |

The final two nonzero sampled words correspond to original CORE code at `0x00100008` and its i.LINK dispatch `0x001152CC`.

## Supported conclusion
The bootloader's own executable bytes **and a much larger high-address transient loading region** are cleared during early game startup. An apparently free high address observed before CORE loading is **not valid evidence for durable guest-owned executable storage**. The correct code-storage decision requires an explicit lifetime/reservation contract and execution validation.

This observation is consistent with an EE reset or a broad software clear during the handoff. It **does not prove which specific routine** performs the clearing, whether all bytes between these samples are zeroed, or anything about EE JIT coherency. PCSX2 PINE reads are memory observations, not instruction-execution traces.

## Remaining work
1. Determine the precise clearing actor, ideally by tracing the original bootloader reset/ExecPS2 call path and matching PCSX2's emulated kernel behavior.
2. Characterize GT3 CORE's own memory manager and find an allocation with a documented lifetime that can hold executable code.
3. Prove survival of an allocated, owned region through the initial game and Arcade menu, then validate cache/JIT behavior before any live adapter installation.
4. Repeat with a complete ISO; do not claim a successful i.LINK connection or racing on the basis of this partial-disc experiment.

## Why the clearing actor is still unresolved
External EE syscall documentation distinguishes `ExecPS2` (syscall `0x07`: resets kernel state and starts the supplied entry) from `LoadExecPS2` (syscall `0x06`: also loads an ELF). This API description **does not itself establish that `ExecPS2` zeros user RAM**. The observed clearing might be explicit game code, a loader/reset side effect, or later CORE startup. The original bootloader's syscall handoff plus these RAM snapshots do not yet identify its instruction address.

Reference: https://psi-rockin.github.io/ps2tek/index.html (EE Syscalls `06h`/`07h`).
Reproduction entry point: `research/gt3/execps2_page_survey.py` (start an original unmodified GT3 disc in PCSX2 with PINE; pass the PINE port or Unix socket and an unused JSON output path).
