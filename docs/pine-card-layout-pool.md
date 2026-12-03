# PiNE.READER card artwork assignment framework

**Status:** persistent metadata plus optional PiNE.Print image output.
With `--reader-capture-prints`, the built-in print worker creates/replaces a
PNG beside each player card. Without captured printer data, magnetic-only
writes render a blank/design-only card image or refresh previous print data.
The image has provisional, not hardware-calibrated, print metrics.
The original Cobra UART and printer acknowledgements remain unchanged.

## Shared per-revision directory layout

```text
reader/games/cobra.jp/
├── designs/
│   ├── CR80_cobra_red.svg / CR80_cobra_red.png
│   ├── CR80_crystalboy_gold.svg / CR80_crystalboy_gold.png
│   └── CR80_lady_blue.svg / CR80_lady_blue.png
└── cards/
    ├── card.bin            # zero-byte blank marker
    ├── card.bin.1          # player magnetic track
    ├── card.bin.1.bak      # optional previous magnetic track
    ├── card.1.print.json   # optional original print capture
    └── card_layout.json    # persistent design selection
```

Each Cobra EX/JP game revision has its own SVG pool and shared player library;
all cabinets of that revision use the same designs. Selection and insertion
markers remain per-cabinet under `slots/slot-N/`. The three user-supplied CR80 designs (Cobra red, Crystal Boy gold, and Lady blue) are bundled in both revision pools. Place a paired 640×1016 PNG next to each bundled SVG to let the standard-library print renderer use it when CairoSVG/Pillow or native Cairo is unavailable. Additional local SVG designs remain optional. To render custom designs on plain Python, also put a pre-rendered RGB/RGBA PNG with the same basename beside the SVG.

## The requested metadata filename: card_layout.json

```json
{
  "schema": "pine-card-layout-v1",
  "cards": {
    "card.bin.1": {"design": "blue.svg", "source": "random"},
    "card.bin.2": {"design": "gold.svg", "source": "override"}
  }
}
```

Only card-to-SVG filenames and assignment provenance are stored, not player
magnetic data or private print payloads.

## Original-game lifecycle

- When Cobra issues original `0xB0` to dispense a new card, the built-in reader
  chooses one SVG filename at random from that revision's validated pool.
- The design assignment is persisted only when the original game successfully
  writes and saves a new numbered card. Cancelled dispenses do not produce
  phantom layout metadata or fabricated magnetic tracks.
- An explicitly selected returning player retains their original design
  across `0x53` rewrites, even when new designs are added to the pool.
- A research-mode manual insertion that generates a separate card snapshot
  inherits its source card's design, where known.
- The optional desktop card picker shows the existing assignment and
  includes a **Design…** button for overriding it without changing the
  69/138/207-byte magnetic tracks. Overrides are immediately persistent.
- PiNE.Print resolves `card_layout.json` at the time of each PNG render.
  A player override therefore changes the artwork used for the next
  reprint or magnetic-only card save. Manual overrides by themselves
  do not instantly rewrite the PNG.
- With no optional image libraries, the renderer uses the paired PNG
  (RGB or RGBA, 640×1016, non-interlaced) for full-color backgrounds and
  draws the printer's captured data over it. Edited/new SVG artwork is
  rasterized directly only with optional Pillow and CairoSVG available.
- When no SVG is selected, or neither SVG rendering nor a valid paired PNG
  is available, the captured data is drawn over plain white. The reader's
  UART response timing and magnetic-card writes are unaffected.

## Safety

Only local regular nonempty SVG filenames under 4 MiB appear in a game's
pool; symlinked design assets and unsafe names are excluded. The reader never
parses or executes SVG content. PiNE.Print validates the SVG tree, rejects
external file and network references and runs the optional rasterizer only
in the asynchronous print worker. Metadata writes are atomic, synchronized
across reader and
GUI processes with an exclusive creation lock, and bounded in file size.
If a process crashes holding card_layout.json.lock, stop the GUI and reader
before manually clearing a stale lock. Corrupted metadata cannot overwrite
the game's successfully written magnetic card; metadata errors are recorded
separately. Missing templates leave existing card assignments intact.

## Qualification boundary

Synthetic reader tests verify original dispense-time assignment, shared
cabinet inventory, persistent override across magnetic rewrite, safe card cloning,
cancelled dispense, missing artwork, and input validation. Full live paired
gameplay and precise composite printer-image alignment remain unqualified.
See [PiNE.Print PNG export](pine-print-auto-render.md) for the 640×1016
preview geometry and printer-font caveats.
