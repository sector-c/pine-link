# Sanwa supplementary flash: rediscovered Latin printer font bank

**Research date:** 2026-12-02  
**Status:** independently recovered bitmap locations and visual comparison; **printer font-selection path not yet verified**.

This note documents a previously *unmapped in PiNE.LINK* Latin font in the **separate 1 MiB Sanwa card-reader flash dump**. It is a strong candidate for the slender, deep-centered letterforms visible on period arcade save cards. It is **not** proof that every card reader, Cobra cabinet, or Namco game uses this exact bank. The accompanying script reproduces the mapping from a **user-supplied** dump. The repository contains **no extracted ROMs, bitmap font table, or game artwork**.

## Sources, provenance and scope

| Item | Check / role |
| --- | --- |
| `MBM29F800BA.BIN`, supplementary flash | 1,048,576 bytes, SHA-256 `98517b360b4dc75e25dcfe755a587ae128c8ac1d50410f22b2718154c2ea33a3` |
| `crp-1231br-10_ver01.07.epr` | 131,072 bytes; CRC32 `D1BA64B3`; SHA-256 `ac0d07772ea4e22abda376f5eb8ba80d12ecfbfb29421001866ee4e0aabc0d6d` |
| `crp1231lr10_ver0110.ic2` | 131,072 bytes; SHA-256 `ab22e0e813cfd1f1024d16c6488f523ac3fbee7f098c4ff733d36b51e8935ff0` |

The external **Arcade-Projects card-reader emulation discussion** contributed the hardware research and original second-flash dump; see [the supplementary-flash discussion](https://www.arcade-projects.com/threads/naomi-2-chihiro-triforce-card-reader-emulator-initial-d3-wmmt-mario-kart-f-zero-ax.814/page-47). Our mapping of the Latin cells below is a follow-up analysis of that supplied binary, **not an assertion that we made the first font dump**. See also [earlier custom-glyph and protocol research](https://www.arcade-projects.com/threads/naomi-2-chihiro-triforce-card-reader-emulator-initial-d3-wmmt-mario-kart-f-zero-ax.814/page-28).

## The mapped Latin banks

The flash contains 8,192 fixed **128-byte records**. The first 24 of each record's 32 rows contain a 24×24 bitmap: **four bytes allocated per row, with only the first three carrying the 24 active pixels**. Each eight-bit source byte is read least-significant-bit first. For readable Latin orientation, reverse the **entire 24-pixel decoded row**, *not each byte separately*. The remaining eight rows and fourth byte in each row are padding.

| Characters | Flash slot range | Start byte offset | Count |
| --- | --- | --- | ---: |
| Digits `0-9` | `0x0590-0x0599` | `0x02C800` | 10 |
| Uppercase `A-Z` | `0x0981-0x099A` | `0x04C080` | 26 |
| Lowercase `a-z` | `0x0D81-0x0D9A` | `0x06C080` | 26 |

**Example:** uppercase `M` resides in flash slot `0x098D`, beginning at offset `0x04C680`. The same decoding finds a coherent full alphabet around it. Zero `0` is at `0x0590` (`0x02C800`) and is *unslashed*. In this exact flash image, `M` has a **20×19 visible-pixel bounding box** within its 24×24 cell (inclusive coordinates `x=2..21, y=3..21`).

**False lead corrected:** cells `0x0301-0x031A` superficially resembled a second alphabet but are **not** a confirmed continuous `A-Z` set. Do not use that preliminary range.

### Why this matters

The 128 KiB Sanwa **BR v01.07** and **LR v01.10** firmware dumps have an 18,586-byte common bitmap-font region after correcting the BR ROM's 16-bit word byte order. All **95 printable ASCII slots** and both sets of **63 halfwidth Katakana** slots in that mapped region match **byte-for-byte** across the two firmware versions. But the earlier firmware `M` has a *shallow* center meeting point and roughly **11×18** ink bounds. The newly mapped **supplementary-flash `M` has a deeper central vertex**, visibly closer to the narrow `NAMCO` lettering on a photographed *Mario Kart Arcade GP* save card.

Narrowing the decoded flash Latin glyphs to approximately **65–70% of their storage-cell width** (without altering height or underlying bitmap topology) produces a notably closer **visual approximation** of the photographed card lettering. This is an experimental display transform, **not** a measurement of the original thermal head's pixel pitch or a verified hardware print setting. Photographs, scaling and antialiasing limit quantitative confidence. The Mario Kart photograph **does not independently prove** that Cobra uses this same bank.

## Reproduce locally

The standard-library extractor below only reads a dump supplied by the researcher. No ROM images or extracted font data are committed.

```sh
python tools/recover_sanwa_flash_latin.py /path/to/MBM29F800BA.BIN
# ZIP containing the same file is also supported:
python tools/recover_sanwa_flash_latin.py /path/to/MBM29F800BA.zip --preview ./latin-preview.pbm
python -m unittest -v tests.test_sanwa_flash_latin
```

`--preview` writes a **PBM monochrome preview** with the 62 mapped glyphs as a contact sheet. No third-party imaging dependency is required. The tool refuses dumps that don't match the documented 1 MiB size and SHA-256; it is not a generic font extractor for arbitrary chips.

To verify the genuine user's source, compare its hash and reproduce `M`'s pixel bounding box; the script prints the selected cell indices, offsets, and ink bounds.

## Printer-protocol distinction and remaining work

* Cobra sends 24×24 **game-specific glyphs** through Sanwa command **`0x7A`**, proven by original EX/JP guest traffic and EE staging. Cobra's ordinary word **`NORMAL`** is sent as character codes through **`0x7C`**, not as repeated `0x7A` bitmaps.
* A recorded Cobra print job changes the `0x78` settings payload from **`700000`** to **`710000`** between print passes. In the BR firmware, the second setting affects downstream processing/control bytes; **a font-bank change has not been demonstrated**.
* The next decisive test is a **BR firmware `0x7C` character-code → font-address → raster/head-buffer trace**, ideally validated against actual printer output. That is required before asserting the supplementary bank is the printer's selected ASCII font.
* PiNE.Print's current Latin substitute remains unchanged by this research. Future optional **local, user-supplied ROM-backed rendering** should keep source-glyph pixels intact, permit calibrated display width, preserve genuine `0x7A` uploads, and fall back when no local dump is present.

### Research references

* [Cobra original `0x7A` font staging](pine-reader-cobra-ex-font-recovery.md)
* [PiNE.Print's current renderer and limitations](pine-print-auto-render.md)
* [Cobra EX/JP printer protocol qualification](pine-reader-cobra-printer-qualification.md)
* [Arcade-Projects Sanwa card reader emulator and flash discussion](https://www.arcade-projects.com/threads/naomi-2-chihiro-triforce-card-reader-emulator-initial-d3-wmmt-mario-kart-f-zero-ax.814/page-47)

**Publication note:** This is the PiNE.LINK team's dated, reproducible mapping of the previously unidentified Latin cells in the supplied supplementary dump. No claim of worldwide discovery priority or verified physical printer fidelity is made.
