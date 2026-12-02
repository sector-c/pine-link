# Consolidated `crp-1231br-fonts.bin` resource

**Status:** font-only runtime integration, with bit-exact comparisons to the
previous ROM-backed renderer. This does **not** emulate printer firmware.

`adapters/reader/fonts/crp-1231br-fonts.bin` is a ZIP-structured font-only resource
(329,185 bytes; the `.bin` extension is the selected project filename).
It combines the presently mapped glyph data from the supplementary Sanwa flash
and BR resident printer ROM without copying the remainder of either full ROM.
The executable firmware is neither included nor needed for the print preview.

The default reader font selection has three levels:

1. **Original hardware dumps**, when present in `adapters/reader/fonts/`:
   `MBM29F800BA.BIN` (supplementary flash) and
   `crp-1231br-10_ver01.07.epr` (resident). Each bank is selected
   independently: if only one original dump is present, the other bank is
   loaded from `crp-1231br-fonts.bin` when available.
2. **Bundled `crp-1231br-fonts.bin`**, containing the currently mapped bitmaps,
   used for any bank lacking its corresponding verified hardware dump.
3. **Bundled BIZ UD Gothic raster**, `BIZUDGothic-SJIS.raster`, used for
   glyphs not covered above or when neither Sanwa source can supply a character.
   The source TTF and Pillow are optional, not part of the printer distribution.
   Its version, upstream download reference, exact source TTF SHA-256 and the
   SIL Open Font License 1.1 are documented in
   `adapters/reader/fonts/README.md` and `OFL-BIZUDGothic.txt`.

Override with `--font-source auto|hardware|pack|fallback` on the reader
CLI, or `PINE_PRINT_FONT_SOURCE`. The `pack` override explicitly selects
the canonical `crp-1231br-fonts.bin`; the old `rebuilt` override is not supported.
If the selected source is absent, the BIZ UD Gothic fallback provides
printable characters instead of failing a print job. The built-in
5x7 emergency glyph remains for unsupported codepoints.

Original hardware binaries are **never bundled** with the repository.
Keep any research dumps outside the distribution unless independently licensed.

### Contents and provenance

- 6,941 mapped supplementary flash bitmap cells, copying the first 96 row
  bytes (24 x 32 physical bit rows) from each 128-byte firmware cell. The atlas
  stores logical original cell addresses in `flash_slot_ids_u16le.bin`.
- 278 resident bitmap records, each 72 bytes, in logical (word-swapped) order,
  covering the identified original resident font region.
- Font mapping and SHA-256 source hashes in `manifest.json`, including the
  provisional JIS candidate mapping. The ZIP contains no ROM header or CPU code.
- Original source SHA-256: supplementary flash
  `98517b360b4dc75e25dcfe755a587ae128c8ac1d50410f22b2718154c2ea33a3`,
  BR resident `ac0d07772ea4e22abda376f5eb8ba80d12ecfbfb29421001866ee4e0aabc0d6d`.

### Attribution, originality, and redistribution status

`crp-1231br-fonts.bin` is a **PiNE.LINK-authored, reverse-engineered font atlas**:
its container layout, source identification, bitmap decoding, extraction tool,
character-address mappings, validation and reader integration were developed by
this project. It is **not** an executable firmware dump and does not contain
original printer program code.

**The glyph pixels themselves are derived from the original Sanwa bitmap font
records.** They were selected and repackaged from the supplied firmware data,
not independently redrawn as new designs. Accordingly, "reverse-engineered
reimplementation" describes the *software and atlas format*, but does not
mean the bitmap records are original artwork or that the file is a clean-room
re-creation.

The project documents this provenance for preservation and interoperability.
It does **not** assert a Sanwa license, public-domain status, or an automatic
educational/nonprofit redistribution exception for the packed glyph data.
Typeface designs are generally not copyrightable *as such* in the United
States, but that rule does not resolve every claim about digital font files,
programs or independently creative pictographs. Treat the packed glyph asset's
redistribution status as legally unverified; the upstream BIZ UD Gothic font is
separately licensed under SIL OFL 1.1. Any public distribution decision should
be reviewed in the applicable jurisdiction. Original full ROM dumps remain
user-supplied only and are excluded from the repository.

The reader verifies the expected three binary entries by **fixed** SHA-256
hashes, sizes, slot validity and declared source identity before constructing
in-memory sparse bitmap address spaces. It uses the **same** existing native
glyph-decoding code for the packed font and original ROMs. Damaged packs are
rejected rather than silently producing different glyphs.

### Rebuild

From the repository root, with independently provided original dumps:

```sh
python tools/build_sanwa_fontpack.py \
  /path/to/crp-1231br-10_ver01.07.epr \
  /path/to/MBM29F800BA.BIN \
  --out /tmp/crp-1231br-fonts.bin
```

The builder verifies the exact source-file SHA-256 values before generating
any output and re-reads every packed bitmap record afterward. To replace the
bundled file intentionally, copy the validated output to
`adapters/reader/fonts/crp-1231br-fonts.bin` and run the regression tests.

### Print replay and parity qualification

```sh
# Uses the bundled crp-1231br-fonts.bin automatically; no firmware files needed.
python tools/replay_sanwa_print.py capture.json /tmp/pack.png

# Comparator with both original raw dumps provided explicitly:
python tools/replay_sanwa_print.py capture.json /tmp/original.png \
  --flash /path/to/MBM29F800BA.BIN \
  --resident /path/to/crp-1231br-10_ver01.07.epr

python -m unittest tests.test_sanwa_font_pack tests.test_sanwa_font_runtime \
  tests.test_sanwa_raster_semantics tests.test_reader_print_render -q
```

**Observed qualification on 2026-12-02:** the prior genuine Cobra EX
PRINT TEST capture, `cta-print-job-v2`, produces byte-identical PNG files at
640 x 1016 when rendered with the packed font or both original ROMs:
**zero differing pixels**. All 14,098 sampled calls covering both widths of
candidate Japanese/Latin glyphs and 326 calls covering resident ASCII,
Katakana weights and double-height digit variants also matched in an exhaustive
local comparison. This comparison does not establish that the provisional
printer geometry or undocumented bank-selection rules match physical hardware.
There was no new live game print in this font-package experiment.

### Preserved unknowns

Cobra's player-specific item icons and progression graphics are uploaded by
the game during printing via `0x7A` and are **not** stored in this font pack.
Unidentified supplementary flash banks, any resident code outside the known
region, and hardware selection rules remain unqualified. Keep the complete
original files in the separate research archive. The extracted bitmap glyphs
may be subject to third-party intellectual-property rights. This is a research
resource and does not establish a redistribution license.
