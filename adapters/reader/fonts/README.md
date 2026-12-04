# PiNE.PRINT font assets

Font priority is automatic: **verified original Sanwa hardware dumps** (if the
user installs them in this folder), then **`crp-1231br-fonts.bin`**, then **BIZ UD
Gothic**. The original flash and resident dumps are selected independently,
so supplying one original allows the packed other bank to remain usable.

- `crp-1231br-fonts.bin`: reverse-engineered PiNE.LINK bitmap atlas, containing
  extracted Sanwa glyph **pixels** and project-authored mappings, packaging,
  validation and decoding. **Not executable firmware.** The bitmap artwork
  was not clean-room redrawn and has no independently verified redistribution
  license. See `docs/peripherals/printing/sanwa-fontpack-integration.md` for full provenance.
- `BIZUDGothic-SJIS.raster`: pre-rendered Shift-JIS glyph cache derived
  from BIZ UDGothic Regular. Licensed under the **SIL Open Font License 1.1**;
  the copyright notice and full license are retained in `OFL-BIZUDGothic.txt`.
  The reader uses this cache without Pillow or the original `.ttf` file.

### Reproducing the optional fallback font

The original `BIZUDGothic-Regular.ttf` is **not bundled** because the
printer runtime only needs the raster cache. Its source provenance is:

- Typeface: **BIZ UDGothic Regular**, version **1.05**; copyright 2022
  The BIZ UDGothic Project Authors (Morisawa / Google Fonts).
- Upstream download page: <https://github.com/googlefonts/morisawa-biz-ud-gothic/releases/tag/v1.05>
- Direct upstream TTF download (versioned): <https://raw.githubusercontent.com/googlefonts/morisawa-biz-ud-gothic/v1.05/fonts/ttf/BIZUDGothic-Regular.ttf>
- Google Fonts distribution page: <https://github.com/google/fonts/tree/main/ofl/bizudgothic>
- SHA-256 of the **exact supplied TTF used to generate this raster cache**:
  `e267830408f04daf92858d89477f2df8539c05ee4fe597d13ffdcaa7565b519e`
- Size of that exact TTF: **4,486,740 bytes**.

**Important:** The upstream download links identify the official font source,
not a guaranteed byte-identical copy of the supplied file. Even files marked
version 1.05 can differ by build or font metadata. Compare the SHA-256 before
rebuilding or claiming bit-exact reproduction of this raster cache. A fresh
upstream download that differs in hash may generate slightly different pixels;
existing `BIZUDGothic-SJIS.raster` is the tested runtime artifact.

Optional **user-provided** original hardware dumps, NOT bundled by this
repository:

- `MBM29F800BA.BIN` (supplementary flash)
- `crp-1231br-10_ver01.07.epr` (printer resident ROM)

Override the automatic priority with `--font-source auto|hardware|pack|fallback`
(or `PINE_PRINT_FONT_SOURCE`). The `pack` mode selects `crp-1231br-fonts.bin`;
there is no `rebuilt` mode or `rebuilt-fonts.bin` file.

No glyph bytes, graphics or firmware are represented as independently
licensed by Sanwa simply because this is a nonprofit preservation project.
