# Licensing and third-party redistribution

## PiNE.LINK license selection

The project declares **GNU General Public License version 3 only** (`GPL-3.0-only`) in the root `LICENSE` file. This covers PiNE.LINK material for which the maintainers hold the necessary licensing rights, except for components expressly covered by their own notices.

The transition from PolyForm Noncommercial should be reviewed by maintainers before merging this change. Check the copyright ownership of existing contributions and any imported materials. Only the relevant copyright holder, or a person with permission, may grant new license terms for an existing contribution. Publishing a new license file alone cannot relicense unrelated third-party code. Previous PolyForm releases and existing licenses are not retroactively revoked by this repository change.

## Third-party projects used with PiNE.LoCo

| Project | Code license (as reviewed 2026-11-30) | Packaging guidance |
| --- | --- | --- |
| [YACardEmu](https://github.com/GXTX/YACardEmu) | GPL-2.0-or-later (source notices; repo includes GPLv2 `license.txt`) | Preserve upstream attribution, license and corresponding source on binary distribution. When exercising the later-version option, GPLv3 is available. |
| [YACardEmu-imas](https://github.com/PeanutNeko/YACardEmu-imas) | GPL-2.0-or-later source notices, GPLv2 `license.txt` | Preserve attribution to upstream and fork authors, modification notices, relevant source, and GPL obligations for each covered component. |
| [Cobra The Arcade Password Generator](https://github.com/FelizGato56/Cobra-The-Arcade-Password-Generator) | MIT | Preserve copyright and MIT license if reusing its source. The LoCo research notes reference it but do not bundle it. |
| [PCSX2x6](https://github.com/PS2Homebrew-arcade/pcsx2x6) | Determine file/dependency licensing in the exact distribution | A separately built emulator must retain its own applicable licenses and source-distribution notices. PiNE's GPLv3 license does not change those rights. |

**Distinct processes:** A separately executable YACardEmu reader does not become PiNE.LINK-owned code merely because PiNE supervises its lifecycle. Bundling a reader binary still triggers the applicable GPL distribution requirements for that binary. Whether a more tightly integrated combined work imposes additional obligations depends on the actual integration and the applicable licenses.

## GPLv3 distribution checklist

- Include the complete applicable GPLv3 license and copyright notices for PiNE.LINK.
- Make the covered corresponding source code available with distributed binaries, using one of the GPLv3-permitted methods. Include required build/install scripts and modification notices as applicable.
- Preserve upstream notices and offer corresponding source for any bundled GPL-licensed reader or emulator according to each component's license.
- Keep original game dumps, copyrighted game assets, BIOS, dongles, commercial ROM data, and user card dumps out of the source distribution. Changing PiNE.LINK's license does not authorize distribution of those materials.
- Review external contributions and dependencies for conflicting terms before declaring a combined build distributable under GPLv3.
- For future source files, use `SPDX-License-Identifier: GPL-3.0-only` where PiNE.LINK owns the applicable licensing rights, alongside copyright notices.

This document is developer guidance, **not legal advice** and not a substitute for a contribution provenance review.

References: [GNU GPLv3](https://www.gnu.org/licenses/gpl-3.0.en.html), [GNU GPL FAQ](https://www.gnu.org/licenses/gpl-faq.html), [How to Use GNU Licenses](https://www.gnu.org/licenses/gpl-howto.en.html).
