# Cobra EX live PRINT TEST and experimental Sanwa ROM font integration

**Date:** 2026-12-02 (Arizona).  **Status:** authentic game-side print commands, printer completion handshake, saved print source and proof-of-concept ROM rendering verified. The physical Sanwa controller's exact resident glyph-selection logic is **not** proven.

## Runtime qualification

Using the user's supplied PCSX2x6 v0.2.22 Linux AppImage, System 246 BIOS, Cobra EX game image, and the PiNE.LINK main snapshot in an isolated Xvfb emulator session, the game booted and connected over `/tmp/pcsx2.sock`. The hub log recorded `OWNER_READER_HANDSHAKE verified cobra.ex` and `READER CONNECTED slot=1 protocol=cobra.ex adapter=sanwa_c1231lr`. The original game's cabinet Game Options had initially shown `CARD R/W: NONE`; a subsequent service-menu check showed `CARD R/W: ON` before the qualified print test. The original service-menu PRINT START action was used, with the guarded original IOP UART TX-burst workaround active (`OWNER_IOP_TX_BUDGET_INSTALLED profile=cobra.ex limit=255`).

The live emulator displayed `PRINT TEST COMPLETED` and `PLEASE CHECK CARD PRINTING`. The hub-owner trace logged:

| Original command | Observed result |
| --- | --- |
| `0xB0` dispense | Two original outgoing requests |
| `0x53` magnetic write | One 80-byte wire frame |
| `0x7C` print text | Two frames, 210 and 41 bytes |
| `0x80` eject | Original eject, completed |

For each `0x7C`, four enquiry-status responses were captured, in order: `R/P/S=32/30/33`, `31/30/33`, `31/30/33`, `31/30/30` (values are hex-encoded ASCII status bytes). The reader saved a 69-byte card file and associated `cta-print-job-v2` JSON and PNG. The print-job captures are the authoritative inputs to the offline renderer, not the physical media's pixel calibration.

## Actual game print stream

The first `0x7C` layer carries the fullwidth characters `ＰＲＩＮＴＴＥＳＴ`, three `ESC g` references to original dynamically uploaded `0x7A` bitmap slots, repeated fullwidth circle/square/star graphics, `TESTTEST`, `123456`, and a `TEST   PASS   WORD   TEST` line. Its condition bytes are the ASCII string `700000` (`37 30 30 30 30 30`). The second `0x7C` layer uses `ESC s 22`, followed by ASCII `123456` and normal-mode reset, under ASCII conditions `710000` (`37 31 30 30 30 30`). `0x11` height-only and `0x14` reset also occur in the first layer.

**Critical limitation:** this observes the _game's intended character codes, print-command settings, and dimensions_. The actual physical Sanwa firmware's font-address lookup, row/column quantization, pass compositing and ink/color rendering remain untraced. Do not assert that `0x78 700000` selects the wide bank or `0x78 710000` selects the narrow bank without a printer firmware execution trace.

## Recovered ROM banks and proof of concept

The original 1 MiB `MBM29F800BA.BIN` SHA-256 is `98517b360b4dc75e25dcfe755a587ae128c8ac1d50410f22b2718154c2ea33a3`.

Two verified 62-character resident Latin sets at their original 128-byte flash-record addresses:

| Character set | Narrow source slots | Wide source slots |
| --- | --- | --- |
| `0-9` | `0x0290–0x0299` | `0x0590–0x0599` |
| `A-Z` | `0x0301–0x031A` | `0x0981–0x099A` |
| `a-z` | `0x0381–0x039A` | `0x0D81–0x0D9A` |

Both use 4 bytes per physical row, 128 bytes per cell and LSB-first bit decoding. **They have different active widths**: narrow glyphs require reversing an entire 32-bit row and retaining logical x=4..15 (12 source pixels), while wide glyphs require reversing the active 24-bit row (24 source pixels). The narrow capital M occupies 11 ink pixels in width; the wide M occupies 20. A 24-bit-only decoder damages the narrow bank. The whole-record SHA-256 checks below permit a fully original or otherwise zero-sanitized ROM without relying on irrelevant bytes:

- Narrow bank 62-record hash: `15bf8d1223eb1cd7e8d2a10919c3769334ea3da027e9944c7a7a31f1944a1d57`
- Wide bank 62-record hash: `01fe69178bfe6f0a9f14e0340eff65d492576118648b80a6fc55b3502126ac4a`

Local code additions: `adapters/reader/sanwa_fonts.py`, extended `adapters/reader/print_render.py`, tests in `tests/test_sanwa_font_runtime.py` and forensic `tools/analyze_sanwa_print_job.py`. The renderer auto-discovers `adapters/reader/fonts/MBM29F800BA.BIN` or accepts `render_job_png(..., sanwa_flash=...)`. It renders ordinary ASCII from the narrow bank, fullwidth Latin from the wide bank, and leaves the original 0x7A / ESC g bitmap path intact. Missing or invalid ROM and absent glyphs fall back to the existing built-in 5x7 provider. **There is no bundled ROM.**

Four unit-test modules, covering native bitmap decoding, sanitized flash compatibility, fallback and printer capture, ran successfully: `Ran 27 tests ... OK`.

## Outstanding work

1. Map supplementary-flash Japanese and graphical glyphs to their Shift-JIS / JIS indices and verify their bank-specific encoding. Fullwidth circles, squares and stars currently render as missing-character outlines. The user's original 1 MiB flash should not be sanitized further until these banks are understood.
2. Map the resident BR firmware's fonts, including narrow Japanese and double-height numerals, using verified offsets and native byte/word order. Current prototype uses only the supplementary flash Latin sets.
3. Trace the actual physical-printer firmware's 0x78 and 0x7C text-code-to-glyph-address path. Actual glyph selection is still a hypothesis based on glyph width.
4. Calibrate pass compositing, print origin, head pitch and mode scaling against genuine physical card output. The captured 123456 digits visibly overlap in the initial emulator preview, and color remains uncalibrated.
5. Validate actual live auto-render after placing the ROM under reader/fonts/ and confirm normal missing-ROM fallback; tests currently demonstrate the renderer off-line against the captured real print job.

## Local reproduction

```sh
python -m unittest -v tests.test_reader_print_render tests.test_reader_print_capture tests.test_sanwa_flash_latin tests.test_sanwa_font_runtime
python tools/analyze_sanwa_print_job.py /path/to/card.1.print.json
# Optional: show text only when the captured file is not private:
python tools/analyze_sanwa_print_job.py /path/to/card.1.print.json --show-text
```
