# CTA printer source capture in PiNE.READER (experimental)

The separate `sector-c/cta-research/tools/card-printer` CTA-PRT-02
renderer owns visual layout; the original YACardEmu native CardIo/Printer
source is a **behavioral reference**, not a runtime or end-user dependency.
No external YACardEmu source tree, Node installation, AppData storage or
PDF converter is required to use the magnetic reader.

## Opt in to source capture

Use the normal PiNE.LINK entry point (on Windows, `Start.cmd` from a
Command Prompt) with `--reader-auto --reader-capture-prints`. Capture is
**off by default** and requires the built-in Python reader (not an optional
external `--reader-exe`). Windows retains the existing
`--confirm-disposable` reader qualification requirement; double-clicking
`Start.cmd` alone does not enable it. The obsolete `TEST_COBRA_*.cmd`
launchers are no longer included.

The built-in C1231LR preserves the original checked `0x7A` glyph bytes
and `0x7C` wait/now, clear/append, line-offset and print payload bytes.
It snapshots printer glyphs for each **completed** print-now operation,
not for a rejected, interrupted, or queued-only operation. Later glyph
redefinition does not mutate earlier print layers. A completed `0x7D`
erase clears accumulated visual layers; it never alters magnetic tracks.

At magnetic card commit/ejection, the independent bounded worker writes
`cta-print-job-v2` JSON next to the newly created `card.bin`. The
magnetic file remains authoritative. A print-only test with no magnetic
card write has **no** paired filename, so no orphan print file is saved.
No raw print text or glyph contents are logged to console diagnostics.

```text
reader/games/cobra.ex/slot-1/cards/
    card.bin              # independently persisted magnetic card
    card.print.json       # optional reproducible print source
    card.png              # optional lossless PNG rendered from completed job
    card.bin.1
    card.1.print.json
    card.1.png            # additional card uses matching numeric suffix
```

JP uses the separate `reader/games/cobra.jp/slot-1/cards/` directory.
All print data are card-specific and potentially personally identifying,
so enable capture only if retaining those artifacts is desired.

## Rendering and filename pairing

Use the CTA-PRT-02 browser API to render a captured `cta-print-job-v2`
job and call `CtaPrinterRenderer.rasterizePng(model)`. It encodes a
**lossless PNG only**, with no JPEG comparison, compression-quality control,
or additional Node dependency. `pairedImageName('card.bin')` yields
`card.png` and `pairedImageName('card.bin.1')` yields `card.1.png`.
A GUI can store the PNG Blob through its native filesystem API or use
the browser helper `savePairedArtwork` after the user grants the card
directory. This optional step does **not yet run headlessly in PiNE.LINK**:
installing CTA-PRT-02 into the application's future GUI is separate work.

No automatic image is created by the printer emulation process itself.
Only completed jobs can produce source JSON. Exporters run outside
hardware response handling; renderer or disk failure must never become
an emulated printer error. The asynchronous source writer has an eight
job bound and an input size limit of 1 MiB. Missing/export-failed source
is never silently claimed to be a successful visual render.

Offsets are logical; physical scaling, actual printable card dimensions,
origin and real-game multi-print layering still require live qualification.
Do not claim a successful PRINT TEST without capturing the game reaching
the real `0x7C` print command and its R/P/S acceptance sequence.
