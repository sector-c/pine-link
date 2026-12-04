# Cobra EX/JP virtual-printer protocol qualification

**Status:** staged protocol implementation; Linux and Windows PRINT TEST pass is **not** claimed. The PDF renderer is maintained separately. No image output, print job files or card payload logging are enabled by this change.

## Independently matched original game code

The original EX and JP EE code images supplied for testing were compared instruction-by-instruction; do **not** transplant EX addresses into JP without checking the full executable fingerprint.

| Purpose | Cobra EX | Cobra JP |
| --- | --- | --- |
| Card-printing state machine | `0x002F1090` | `0x002F1210` |
| Font constructor 1 | `0x002EB430` | `0x002EB5B0` |
| Font constructor 2 | `0x002EB63C` | `0x002EB7BC` |
| Checked 81-byte font staging frame | `0x00CED570` | `0x00CED770` |
| Main progress card template | `0x0058C5A0` | `0x0058C7A0` |
| Points / NEXT template | `0x0058C680` | `0x0058C880` |
| Max-points template | `0x0058C630` | `0x0058C830` |

The independently verified JP font-constructor instructions are guarded in `stock_uart_font_source.py`. PINE reads and code fingerprints are observation-only. The bridge forwards a torn font frame only if a recent, double-read, checksum-verified frame has matching stable edges, slot and revision. An unverified torn frame fails closed instead of being sent merely to induce a NAK.

## Printer state and original YACardEmu reference

Observed original source: `Includes/CardIo.cpp`, `Includes/CardIo.h` and `Includes/C1231LR.h` from the provided YACardEmu CI snapshot. The built-in Python C1231LR now reports:

- `0x7A`: accept a 73-byte slot-plus-glyph payload; 24x24 monochrome, 72 bytes; no card required. Malformed checksums NAK; size mismatch does not invent glyph data.
- `0x7B`: image print requires a card; without one, first enquiry reports P=`0x35` and S=`0x33`, then S=`0x30`.
- `0x7C`: text print requires at least three option bytes and a card. With a card, the **first** enquiry reports R=`0x32`, S=`0x33` (thermal head), **second** and **third** R=`0x31`, S=`0x33` (magnetic head, still busy), and **fourth** R=`0x31`, S=`0x30` (completed).
- `0x7D`: erase uses the same thermal-to-magnetic busy/completion sequence. A missing card reports P=`0x35` and a short print-text request reports P=`0x41`.
- `0x7E`: barcode command checks missing-card error P=`0x38` on the second enquiry, not immediately on receiving the command.

A completed print is counted only after the completion-status enquiry. An interrupted job does not produce a false completion. The magnetic card bytes, persistent card-file layout and read/write/eject logic are deliberately unchanged.

## Remaining live gates

1. Confirm Cobra EX and JP initialization and FONT `0x7A` ACK/status transfer on **fresh** disposable VM boots. Record only command IDs, frame sizes, repair counts and status bytes, not saved card content.
2. Reach the first actual `0x7B`/`0x7C`/`0x7D` command during PRINT TEST and compare every status reply to the original native game's decision in the print state machine. The prior captured trace contained 34 font transfers and **no `0x7C`**, so printer acceptance remains unproven.
3. Re-run magnetic READ/WRITE TEST after printer changes, including readback equality, eject persistence, independent EX/JP cards and fully closed emulator restarts.
4. Hand the validated print-command stream and font packets to the separate PDF application only after a versioned print-data interface is agreed. Do not make rendering a condition for reader protocol success.

Stock PINE writes to IOP RX are subject to emulator-reset races. No VM GUI Reset during a leased reader session. Never reuse stale same-process guest data for another printer session.
