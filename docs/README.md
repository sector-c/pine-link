# PiNE.LINK documentation

Browse [per-game link requirements and cabinet settings](link-setup.md) alongside the [compatibility list](compatibility.csv).

[Developer overview](project/developer-overview.md) maps the entry points and runtime code.

## Game guides

| Game | Start here |
| --- | --- |
| Cobra: The Arcade | [Native link (Start.cmd)](games/cobra/cobra-native-attach.md) · [Non-blocking completion design](games/cobra/cobra-nonblocking-completion.md) · [Link and dual readers](games/cobra/pine-cobra-dual-reader-link.md) · [Network static analysis](games/cobra/cobra-ex-link-static.md) |
| Gran Turismo 3 | [Native i.LINK (Start.cmd)](games/gran-turismo-3/gt3-native-ilink.md) · [Current PINE relay](games/gran-turismo-3/gt3-pine-relay.md) · [Static analysis](games/gran-turismo-3/gt3-us-110-static.md) |
| Ridge Racer V Arcade Battle | [Native i.LINK (Start.cmd)](games/ridge-racer-v/rrv-native-ilink.md) · [i.LINK relay and cabinet setup](games/ridge-racer-v/rrv-ilink-relay.md) · [Revision fingerprints](games/ridge-racer-v/revision-fingerprints.md) |
| Silent Scope 2 | [Native i.LINK (Start.cmd)](games/silent-scope-2/ss2-native-ilink.md) · [Relay testing guide](games/silent-scope-2/ss2-experimental-testing.md) · [Static analysis](games/silent-scope-2/ss2-us-ilink-static.md) |
| Tekken 5 Dark Resurrection | [Cab to Live Monitor relay (TED1 + TEDL)](games/tekken-5/t5dr-live-relay.md) |
| Time Crisis 3 Arcade | [Native i.LINK (Start.cmd)](games/time-crisis/tc3-native-ilink.md) · [Relay setup](games/time-crisis/tc3-tc4-arcade-link.md) · [Arcade protocol research](games/time-crisis/tc3-tc4-arcade-foundation.md) |
| Time Crisis 4 Arcade | [Native link (Start.cmd)](games/time-crisis/tc4-nonblocking-completion.md) · [Windows beta](games/time-crisis/tc4-windows-native-beta.md) · [LIBNET RPC reference](games/time-crisis/tc4-libnet-rpc-boundary.md) |
| Time Crisis II / 3 (PS2) | [Native i.LINK (Start.cmd)](games/time-crisis/tc-ps2-native-ilink.md) · [TC II static analysis](games/time-crisis/tc2-us-ilink-static.md) · [TC3 JP comparison](games/time-crisis/tc3-japan-comparison.md) |

## Hardware and platform guides

- [Card readers](peripherals/reader/pine-reader.md) and [reader operation and shared cards](peripherals/reader/pine-reader-auto-activation.md)
- [Card layout and artwork](peripherals/printing/pine-card-layout-pool.md), [PNG printing](peripherals/printing/pine-print-auto-render.md), [Cobra PRINT TEST and the UART workaround](peripherals/printing/pine-reader-cobra-print-test-ex-jp-control-flow.md), [Sanwa print raster](peripherals/printing/sanwa-documented-print-raster.md) and [printer fonts](peripherals/printing/sanwa-fontpack-integration.md)
- [LoCo transport audit](peripherals/loco/loco-transport-audit.md)
- [Automatic slot discovery](hub/automatic-slot-discovery.md), [native attach messages](hub/attach-messages.md) and [GUI engine capabilities](hub/gui-engine-capabilities.md)
- [Windows native primitives](platforms/windows/windows-native-primitives.md)
- [Adapter minimal-intervention policy](project/adapter-minimal-intervention.md) and [licensing](project/licensing.md)
