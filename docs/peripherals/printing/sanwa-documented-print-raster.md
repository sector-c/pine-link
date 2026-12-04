# Sanwa documented print raster implementation

Date: 2026-12-02. Experimental renderer update against supplied pine-link-main(16).zip. No emulator, firmware binaries, extracted glyph data, game captures, or font assets are shipped in this patch.

## Source basis

- Manufacturer's 2003 CRP-1231L samples inside `rw_dll_ver6000-1.zip`, `SNTRWDLL/Sample/CardInitFor1231L.bas` (standard coordinates, media, overwrite, font weight), `CardIssueFor1231L.bas` and `CardUpdateFor1231L.bas` (one-based lines 1 through 20, prepare-only versus print-now, clear versus retain), `SampleLib.bas` (magnification and line occupancy), and `FrmEditImage.frm` (312 x 556 image-editor viewport; model-specific applicability not established).
- Sanwa driver reference: https://web.sanwa-newtec.co.jp/wp-content/uploads/2018/12/dll_reference_manual.pdf
- Genuine earlier Cobra EX PRINT TEST capture, `cobra_live_print_test_capture.json`, schema `cta-print-job-v2`, two cycles. Both use offset 1, clear, and print-now; conditions `37 30 30 30 30 30` then `37 31 30 30 30 30`. First pass contains a double-height header, custom glyphs and ordinary/graphic characters. Second pass has six CRs and `ESC s 22` before its six enlarged digits.

## Changes

Render in native one-bit dots into a persistent working raster. Clear/retain controls affect only the working raster. Prepare-only commands do not commit visible artwork; completed print-now commits it. A numbered `printCycle` capture may replay prior queued mode-0 entries, so commit only its final mode-0 entry. Overwrite replaces the thermal layer and overprint adds dots without clearing the original SVG. This is a digital approximation, not verified thermal chemistry. `0x78` medium 0x37 produces a provisional blue-violet ink, font byte 0x31 requests the heavy resident halfwidth bank, and the coordinates byte must be standard 0x30. The extra captured condition bytes remain uninterpreted. Older captures without conditions use black/additive behavior. Offset zero is accepted as legacy first line; values above 20 and nonstandard coordinates are rejected. Each CR advances by the maximum cell height emitted on the current line, in units of line pitch. A size reset does not discard that maximum. Empty lines advance one pitch; each request starts at its own specified line. This is a replay-qualified model, not a measured controller trace. Custom glyphs retain their original 24x24 packed bitmap; Shift-JIS character parsing remains unchanged.

Native geometry is configurable through `PrintGeometry`: provisional 312 x 560 dots, 28-dot line pitch, centered on a 640 x 1016 CR80 image using 8 dots/mm, original experimental origin (89,93), scale 640/(53.98*8). The sample's image editor is 312 x 556, so the chosen 560 height is a candidate from the related 39 x 70 mm hardware specification, not an exact CRP-1231LR measurement. The exact physical print origin, dot pitch, and CR behavior are not hardware-qualified. The revised line-height model aligns the captured test with the red artwork; physical calibration remains provisional. Blue RGB (48,67,120) is an aesthetic approximation, not a measured media color.

The existing native flash and resident decoders are included from local prior research. Standard halfwidth prefers narrow flash; requested heavy halfwidth prefers the resident bank. Exact internal hardware bank selection is still unproven. The dedicated 24x48 digit bank is not automatically selected; scaling remains the documented command behavior. Japanese JIS lookup is enabled for the exact verified flash; sampled glyph identities and address-range checks are not exhaustive identity verification. Halfwidth Katakana and punctuation can use the BR resident bank. If neither ROM is usable, the built-in 5x7 fallback remains; the planned open-source TTF/OTF fallback is not yet added. No ROM redistribution permission is asserted.

## Local replay

Place your own original files at `adapters/reader/fonts/MBM29F800BA.BIN` and `adapters/reader/fonts/crp-1231br-10_ver01.07.epr`, or pass explicit paths:

```sh
python tools/replay_sanwa_print.py cobra_live_print_test_capture.json replay.png --flash /path/to/MBM29F800BA.BIN --resident /path/to/crp-1231br-10_ver01.07.epr
```

Geometry can be overridden with `--width`, `--height`, `--line-pitch`, `--origin-x`, `--origin-y`, `--scale`. No card files are changed. The renderer used by the existing `PrintJobSink` automatically discovers resources at the path above; missing files are not fatal. No new live emulator session was run for this patch.

## Verification

72 relevant tests passed: reader builtin, card layout, print capture, renderer, printer protocol, Sanwa font runtime, and new raster semantics. Existing two pixel-location assertions were updated to the new geometry. A preexisting card-lock ResourceWarning was emitted by the broader suite, but no test failed. Tests use synthetic glyphs rather than ROM bytes.

Replay of the actual two-cycle capture with both original local resources: first pass 42,526 blue output pixels; second alone 5,227; intersection 539; combined 47,214, exactly the set union. The overlap is in the numeric region, not a buffer-clear error. Whether the physical printer would produce the same ink intersection is not established; do not reposition or drop captured characters simply to conceal it. Both plain and existing red SVG previews were produced. No GitHub push or production installation was made.

## Line-height correction

75 relevant tests passed, including mixed-height lines, size changes without emitted glyphs, and independent overprint origins. With the original capture and both local ROM resources the first pass has 42,655 ink pixels, second pass 5,227, intersection zero, and the combined 47,882 equals their union. The former numeric overlap is eliminated without changing geometry or editing capture bytes. No fresh live emulator test or hardware trace was performed. The remaining card-lock ResourceWarning is unrelated to the renderer.

## Subsequent font-only resource integration

The earlier statement that no bitmap font asset ships in this patch applies to
its original revision. A later local integration provides the compressed,
non-executable `adapters/reader/fonts/crp-1231br-fonts.bin`, with original ROM sources preferred when available, and BIZ UD Gothic
as the open-source fallback. See
`docs/peripherals/printing/sanwa-fontpack-integration.md` for provenance, format, verification and
limits. The original ROM dumps are **not** included.

## Current font hierarchy (2026-12-02)

Reader auto-discovery now selects original verified hardware dumps first,
then the bundled `crp-1231br-fonts.bin` for missing glyph banks, then SIL-OFL
BIZ UD Gothic (TTF plus portable raster cache). The explicit `pack`
selection uses `crp-1231br-fonts.bin`; `rebuilt` is no longer a valid override.
The older text above describes the chronology of the original research patch,
not the current default loader.

## CR80 artwork X-registration refinement (2026-12-02)

The bundled three updated Cobra card-design SVGs show an independently
reproducible horizontal offset in the actual EX PRINT TEST capture. At the old
preview origin x=89, the first row's five 24-dot-circle glyphs inked pixels
from x=163 through x=335, while their target SVG box covers approximately
x=153..332. The rightmost glyph extended past the box. The companion four
circles inked x=412..549 against the right-side box x=400..547.

The default `PrintGeometry.origin_x` is now **82** output pixels (7 pixels left).
The corresponding ink ranges are x=156..328 and x=405..542, inside their
respective boxes with roughly symmetrical margins. The change is applied to
the **entire printer raster**, not the background template, per-glyph artwork,
font bitmap, or captured data. This is a visual CR80-template adjustment;
it does **not** establish the true Sanwa CRP-1231LR mechanical print-head origin.
Callers can still select `PrintGeometry(origin_x=89)` or pass `--origin-x 89`
for historical replay.

The separate Japanese regression confirms that the bundled `crp-1231br-fonts.bin`
returns non-empty bitmap glyphs for `ソラ`, `アリエス`, and sampled hiragana and
kanji. Print-job rendering does not invoke the missing-glyph square-drawing
routine for those characters, in either `pack` or BIZ UD Gothic `fallback`
mode. A Sora-name preview is produced by replacing **only the title text**
inside the previously captured EX PRINT TEST. It is an **offline glyph test**,
not an authentic Japanese Sora card from the game. The visual qualification
is reproducible with `tools/compare_sanwa_card_templates.py`.

### Repeatable preview commands

From the PiNE.LINK repository root:

```sh
python tools/compare_sanwa_card_templates.py \
  tests/fixtures/cobra-print-circles.json /tmp/cobra-calibrated
python tools/compare_sanwa_card_templates.py \
  tests/fixtures/cobra-print-circles.json /tmp/cobra-sora-glyph-proof \
  --test-name ソラ
python tools/compare_sanwa_card_templates.py \
  tests/fixtures/cobra-print-circles.json /tmp/cobra-old \
  --origin-x 89
```

The verified prior red/blue/gold previews reproduce pixel-for-pixel at
origin x=89; the current registered previews use x=82. With the current
origin, using the original resident/flash files or `crp-1231br-fonts.bin`
produces byte-identical PNG output for the recorded PRINT TEST. Of 6,879
valid double-byte Shift-JIS codepoints, the `crp-1231br-fonts.bin` glyph bank
covers 6,846, BIZ UD Gothic covers 31 additional glyphs, fullwidth space
draws no ink, and U+2502 draws a two-dot-wide substitute vertical rule.
That last drawn rule is **not** an extracted Sanwa glyph. This is
regression-qualified renderer behavior, not a completed original Japanese
Cobra gameplay card print or hardware-output comparison.
