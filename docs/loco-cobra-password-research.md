# Cobra password-generator cross-reference for PiNE.LoCo

Research status: **external source reviewed; game-side and physical-card behavior not independently reproduced here**.

## Source

- Public repository: https://github.com/FelizGato56/Cobra-The-Arcade-Password-Generator
- Reviewed `README.md`, `cobra_passgen.py` and `LICENSE` on its main branch.
- Repository published in August 2026; MIT-licensed, copyright 2026 FelizGato.
- Original author reports a reverse-engineered 9-letter customization password generator tested on real arcade hardware for both English and Japanese Cobra. This is an **author-reported hardware qualification**; PiNE has not reproduced it.

## Findings that can aid future reader implementation

1. Password validation routine, as reported by the source:
   - JP: `0x002F0D20`
   - EN/EX: `0x002F0BA0`
   - Offset between these addresses: `0x180`. Do not apply that code delta to unrelated addresses or data fields without independent qualification.
2. Player display-name encoding:
   - Up to 9 stored bytes.
   - Per-character mapping, including uppercase/lowercase, numerals, symbols and Hiragana/Katakana.
   - Example: display name `FGB` becomes stored bytes `41 42 3D` according to the tool.
   - Validation derives `nameSum` (sum of 9 bytes) and `nameLen` (last nonzero slot + 1).
   - The source documents the *logical field encoding*, **not its offset in the actual 207-byte Sanwa track image**. Avoid assuming any card layout.
3. Character customization unlock mask:
   - `0x01` Young Cobra
   - `0x02` Emeralda
   - `0x04` Rainbow Psycho-Shot Cobra
   - `0x08` Rainbow Psycho-Shot Lady
   - `0x10`, `0x20` Cobra hitscan options
   - `0x40`, `0x80` Lady hitscan options
   - The source claims one password grants one specific bit.
4. Password algorithm:
   - 9 characters drawn from a substitution alphabet and decoded as a base-26 integer.
   - The tool constructs 5 little-endian bytes; byte 2 is an XOR key (chosen zero by the author), byte 3 is the requested unlock mask.
   - Lower bits encode player name checksum/length; a mod-64 slice checksum is packed in the upper bits of byte 4.
   - Independent in-game verification and binary cross-check against supplied original EX/JP executable remain TODO.

## Correct architectural interpretation

This generator restores the original **discontinued companion website's customization-code service**, not the **magnetic reader's serial protocol**. Password entry requires game-side UI and a usable Psychogun Card. It cannot make stock PCSX2x6 accept reader RX data, determine precise card track layout, save progression or prove card I/O is functioning.

Useful future qualification:
- Compare `decode_web_password` at the reported two addresses against the EX/JP original disassemblies; confirm actual bytes and function semantics.
- Once isolated card-reader transport works, create disposable cards with known names, enter a matching generated code *through game UI*, save/eject/restart/reinsert, and verify the unlock bit persists independently per cabinet.
- Compare card images before/after to locate name and customization fields, with attribution, hashes, and known input/output captures; never infer offsets from only a password.
- Optional future PiNE.LoCo GUI feature: a local "Customization code" tool that accepts a player name and offers original-website-equivalent codes. This is not a dependency for Phase 1.
- MIT attribution is required when reusing copied generator code; do not silently combine GPL YACardEmu implementation into the PolyForm-licensed core.

Related work:
- PR39 PiNE.LoCo Phase 1 read-only parser and local store
- CTA research `docs/setup/PHASE04-CARDLESS.md` notes EX card UART framing and game-side progression logic, not a validated card image.
