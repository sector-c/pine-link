# PiNE.READER card artwork assignment framework

**Status:** persistent metadata plus optional PiNE.Print image output.
With `--reader-capture-prints`, the built-in print worker creates/replaces a
PNG beside each player card. Without captured printer data, magnetic-only
writes render a blank/design-only card image or refresh previous print data.
The image has provisional, not hardware-calibrated, print metrics.
The original Cobra UART and printer acknowledgements remain unchanged.

## Shared Cobra design pool with revision-specific card storage

```text
reader/games/
├── cobra/
│   └── designs/              # one pool of original Cobra EX/JP card art
│       ├── CR80_cobra_red.svg / CR80_cobra_red.png
│       ├── CR80_crystalboy_gold.svg / CR80_crystalboy_gold.png
│       └── CR80_lady_blue.svg / CR80_lady_blue.png
├── cobra.ex/
│   ├── designs/              # optional EX-specific overrides (may be absent)
│   ├── cards/                # EX tracks, prints, card_layout.json
│   └── slots/slot-N/         # per-cabinet selections and insertion state
└── cobra.jp/
    ├── designs/              # optional JP-specific overrides (may be absent)
    ├── cards/                # JP tracks, prints, card_layout.json
    └── slots/slot-N/         # per-cabinet selections and insertion state
```

The three bundled CR80 designs (Cobra red, Crystal Boy gold, Lady blue) now
exist **once** under `reader/games/cobra/designs/`. Both EX and JP discover
that shared SVG pool for card dispensing, UI overrides, and print rendering.
Each SVG ships with a matching 640×1016 RGB/RGBA, non-interlaced `.png`;
prints always use that PNG, so full-color printing needs no CairoSVG/Pillow.
The SVGs are the editable source: after editing one, export its PNG again.

EX/JP magnetic cards, saved layout metadata (`card_layout.json`), and reader
state stay isolated by revision. A custom SVG in `cobra.ex/designs/` or
`cobra.jp/designs/` overrides an identically named shared SVG **for that
revision only**. Place its matching PNG beside that local SVG. A copy that is
byte-identical to the shared SVG (left over from older versions) is ignored. Custom filenames are also selectable in
addition to shared names; each path is validated and symlinks are rejected.
With `--reader-state-dir`, create the same `games/cobra/designs/` folder under
the custom state directory and copy the shared artwork there.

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
  chooses one SVG filename from the shared Cobra stock pool plus valid
  revision-specific custom additions. Files with the same name in the local
  revision folder override the shared design.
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
- The renderer uses the paired PNG (RGB or RGBA, 640×1016, non-interlaced)
  for full-color backgrounds and draws the printer's captured data over it,
  whether or not optional image libraries are installed. An SVG without a
  usable PNG is rasterized directly only with optional Pillow and CairoSVG.
- When no SVG is selected, or neither SVG rendering nor a valid paired PNG
  is available, the captured data is drawn over plain white. The reader's
  UART response timing and magnetic-card writes are unaffected.

## Safety

Only regular local SVG files under 4 MiB in either the revision override pool
or the shared Cobra pool are offered; symlinked assets/directories and unsafe
filenames are excluded. The reader never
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
