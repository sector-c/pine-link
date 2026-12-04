# PiNE.Print automatic PNG export (Cobra EX/JP)

**Status:** working programmatic prototype, automated synthetic tests, not a
physically calibrated Namco/Sanwa print simulation. No source ISO, original
card contents, or third-party card artwork is bundled.

## Enable it

When starting the standard PiNE.LINK reader hub, explicitly opt in to printer
source capture and paired image output:

```sh
python pine_link.py --reader-auto --reader-capture-prints \
  --slots /absolute/pcsx2-cabinet-1.sock
```

For Windows reader and printer testing, run the root
`TEST_COBRA_READER.cmd`. It starts one reader bridge with both
`--reader-trace-cards` and `--reader-capture-prints`; do not start a separate
printer hub or another PINE client. It includes the existing
`--confirm-disposable` consent and targets TCP port 28011.
Combined Cobra multiplayer+reader sessions are **Linux-only experimental**.

A completed original print job and subsequent magnetic card save produces:

```text
reader/games/
├── cobra/designs/            # common EX + JP source artwork
│   ├── CR80_cobra_red.svg
│   ├── CR80_cobra_red.png     # user-supplied pre-render, no Cairo needed
│   └── ...                   # Crystal Boy and Lady designs (SVG + PNG)
└── cobra.jp/
    ├── designs/              # optional JP-specific design overrides
    └── cards/
        ├── card.bin          # zero-byte blank-card marker
        ├── card.bin.1        # original-game magnetic track
        ├── card.bin.1.bak    # previous track on managed rewrite
        ├── card.1.print.json # completed original 0x7C queue snapshot
        ├── card.1.png        # PiNE.Print output; auto-created / replaced
        └── card_layout.json  # design association (optional)

# EX uses cobra.ex/cards/ for its distinct player data and layout metadata.
```

The printer data is saved **beside** the player's card, not under AppData.
The filename mapping is stable: `card.bin.1` → `card.1.png`,
`card.bin.2` → `card.2.png`, and so forth.

## Behavior

1. C1231LR processes the original `0x7A` bitmap/font uploads,
   `0x7C` queueing/printing and `0x53` track writes on its ordinary
   UART/status timeline. Only completed print passes are eligible.
2. When the card's magnetic data commits, the reader queues a **bounded**
   immutable print capture to the independent PiNE.Print worker. No
   rendering, filesystem raster decoding or external application ever
   runs inside a hardware reply callback.
3. The print worker atomically commits `card.N.print.json` first, then
   renders a full-resolution, lossless PNG to a temporary file and atomically
   installs it as `card.N.png`. The old PNG remains intact if a new
   render fails. Images do not mutate magnetic tracks.
4. On a managed returning-player rewrite, the paired source and image
   are replaced, retaining the card number and its selected layout. If the
   rewrite has no fresh completed print job, PiNE.Print **refreshes**
   the prior print-source image with the current `card_layout.json`
   design, or creates a blank/design-only image if no source exists.
5. When the assigned SVG does not exist, there are no designs, or the SVG
   cannot be rendered and has no pre-rendered PNG, the renderer falls back
   to a **white** background and still draws the printer data.

## SVG rendering and dependencies

White-background printing requires **only Python's standard library**:
a bounded raster, original 24×24 MSB-first `0x7A` uploaded bitmaps,
a built-in small ASCII font, a Shift-JIS print-data decoder and zlib PNG
encoding.

Card art also needs only the standard library. Every design in the shared
Cobra `games/cobra/designs/` folder is an editable SVG plus a pre-rendered PNG
of the same name (`CR80_cobra_red.svg` → `CR80_cobra_red.png`, 640×1016, 8-bit
RGB or RGBA, not interlaced). **Prints always use the PNG** when it is present
and valid: PiNE.Print decodes it with zlib and paints the captured data over
it, so every machine gets the same result. The SVG is the source for people who
want to edit a design; after editing, export the PNG again.

A revision-specific SVG in `games/cobra.ex/designs/` or
`games/cobra.jp/designs/` overrides a same-named shared design; put its PNG
beside it. A copy that is byte-identical to the shared SVG (left over from
versions that kept the stock designs per revision) is not an override and is
ignored, so the shared PNG is still printed.

Only a design with no usable PNG falls back to rendering its SVG, which needs
both **Pillow** and **CairoSVG** (CairoSVG also needs the native Cairo library,
which a plain Windows Python usually lacks). Without them that card prints on
white and PiNE.Print says so once.

The SVG path validates shared and revision-specific design filenames and rejects external references,
scripts, external CSS, embedded images, foreign objects and DTD/entity
declarations before rendering. This is still experimental and should be used
only with local, user-provided artwork. The optional rasterizer does not
run if the dependencies or valid artwork are unavailable.

## Recovered supplementary Sanwa Latin font (research only)

A user-supplied 1 MiB Sanwa `MBM29F800BA.BIN` flash dump contains a second,
previously unmapped Latin bitmap family: digits at cells `0x0590-0x0599`,
uppercase `0x0981-0x099A`, lowercase `0x0D81-0x0D9A`. Its deep-centered
`M` visually resembles original arcade card lettering more closely than the
shared BR/LR EPROM ASCII bitmaps. Narrow rendering (~65-70% width) is a
**photograph-comparison experiment**, not proven thermal-head calibration.
The exact printer selection pathway through `0x7C`/`0x78` is still unknown.

See [the supplementary-flash Latin font recovery, provenance and offline
extractor](pine-sanwa-supplementary-flash-latin-font.md). **This discovery does
not change PiNE.Print's production font** or bundle a proprietary font ROM;
any future ROM-backed renderer should load a locally supplied dump.

## Important limitations

- Preview canvas: **640×1016 RGB pixels** (approximately CR80 portrait
  aspect ratio). The printable origin, mechanical margins, text pitch and
  physical DPI have **not** been calibrated against an actual Sanwa head.
- Built-in text supports ordinary Latin letters/numbers/punctuation.
  Original **uploaded 24×24 bitmaps** are rendered directly. Other
  Shift-JIS glyphs without a captured font appear as visible placeholders,
  not fabricated Japanese lettering.
- Printing from the original game is not equivalent to reading a card:
  a read by itself produces no new image. A completed magnetic save
  triggers the image update. An incomplete/aborted print is not promoted
  to a new print job.
- Print history across **partial reprints** and exact `0x7D` erase/
  thermal surface reconstruction remain under research. New completed
  print snapshots replace old snapshots; this can omit unchanged old
  printed regions. Preserve `.print.json` files for calibration.
- `card_layout.json` changes do not synchronously repaint an image;
  they take effect on the next successful card save or completed print
  export. Incorrect or missing SVG art does not block the card reader.
- The opt-in is intentionally explicit: normal reader sessions do not
  start saving potentially personal print content to disk unless
  `--reader-capture-prints` is selected.

Tests: `python -m unittest -v tests.test_reader_print_capture
tests.test_reader_print_render`. No two-cabinet gameplay+printer live
qualification is claimed.
