# Two-cabinet link setup

Use the [compatibility list](compatibility.csv) to identify your build. Use this guide to assign the two roles and start a session. Rows marked N/A in the CSV have no qualified PiNE.LINK setup here.

Run two separate emulator instances, each with PINE enabled on a different endpoint (for example, Windows ports `28011` and `28012`). Give each arcade cabinet its own writable settings and SRAM. Check the actual SRAM destination in each `.acgame`: naming a manifest `-2P` or choosing the second PINE port does not assign an in-game role. For explicit relay commands, close any hub already using those endpoints. [Slot setup](hub/automatic-slot-discovery.md)

## Arcade cabinets (PCSX2x6)

| Game | First cabinet | Second cabinet | Where the role comes from |
| --- | --- | --- | --- |
| Time Crisis 3 | LINK AS 1, left | LINK AS 2, right (Wesley) | PCSX2x6 JVS cabinet setting on exactly one instance |
| Time Crisis 4 | Left side | Right side | JVS Push4 at boot. Side selection works; the relay is unavailable. |
| Cobra: The Arcade | PCB1 / Cobra | PCB2 / Lady | Native service menu, persisted separately per cabinet |
| Ridge Racer V Arcade Battle | PCB ID 1 (LEFT) | PCB ID 2 (RIGHT) | Native GAME OPTIONS, persisted in SRAM |
| Tekken 5: Dark Resurrection | TED1 Japanese game cabinet | TEDL Live Monitor | Different dongles and software roles. Both players play on TED1. |

### Time Crisis 3 Arcade (NM00012)

1. Boot the same dongle region on both cabinets: JP + JP, EX + EX, or US + US. In **TEST MODE → CABINET**, verify **LINKED** on both.
2. On the right instance only, open **Controller Settings → JVS Controls → Cabinet settings** and tick **Link as 2P (right side)**. Leave it clear on the left. TC3 reads bit `0x80` for the right side on I/O board type 2.
3. Run the matching regional TC3 Arcade beta CMD, or run `python pine_link.py --tc3-link 28011 28012`. Once linked, credit both cabinets and shoot **LINK PLAY** on both mode-selection screens. **COOPERATE WITH YOUR PARTNER** followed by **AREA 1 START** on both screens was verified on an EX pair under Linux. JP and US have fingerprints; the linked stage-start result is EX only. [TC3 setup and live results](games/time-crisis/tc3-tc4-arcade-link.md)

### Time Crisis 4 Arcade (NM00032)

Set the right cabinet's side input **before boot** and leave it clear on the left. TC4 samples **JVS Push4 (bit `0x40`)** at boot. The project verified TC3's named **Link as 2P** checkbox live; the TC4 notes identify the input bit but do not establish the same checkbox mapping for every emulator build. Confirm the mapping in the PCSX2x6 profile you are using.

**Current limit:** PiNE.LINK can fingerprint TC4. The game expects an AN986 USB Ethernet adapter for UDP traffic, and PCSX2x6 does not emulate that adapter. Setting the right side alone cannot start linked play. [TC4 transport findings](games/time-crisis/tc3-tc4-arcade-link.md)

### Cobra: The Arcade (NM00021)

1. Use two matching CBR1 JP or two matching CBR2 EX cabinets. Match the **game and coin settings**. Use the service menu to assign **PCB1 / Cobra** and **PCB2 / Lady**. Check that the assignments survive a cold restart.
2. For the Windows combined link-and-reader setup, start PiNE.LINK **before** cold-booting both cabinets so each reader can complete its startup handshake. Fully close both emulator processes before retrying a linked session. [Combined reader and link setup](games/cobra/pine-cobra-dual-reader-link.md)
3. Look for **LINK ON 2** in the service menu. This is a status display. For Pair Play, credit both cabinets, start with the pedals, then aim at and shoot the **right-hand two-player card on both screens before the countdown ends**. A timeout can select solo play even with a working link. [EX cold-boot and menu verification](../reports/cobra-ex-cold-boot-admission-requalification-2026-11-29.md)

### Ridge Racer V Arcade Battle (NM00001)

Use the same executable revision on both cabinets. In **TEST MODE → GAME OPTIONS → PCB ID**, set one to **1 (LEFT)** and the other to **2 (RIGHT)**. Press Start to edit, Down to change, Start to confirm, and leave through **EXIT**. Each cabinet saves its ID in its own SRAM. On Windows use the normal hub, or run `python pine_link.py --rrv-link 28011 28012` with either endpoint first. Check for **Link** under **HARDWARE CONDITION**. RRV3 Ver. A was live-tested. RRV1 A, RRV1 B and RRV2 B have static fingerprint matches. [Setup](games/ridge-racer-v/rrv-ilink-relay.md) · [Revision evidence](games/ridge-racer-v/revision-fingerprints.md)

### Tekken 5: Dark Resurrection Live Monitor (NM00026)

Boot a Japanese **TED1 Ver. B1** cabinet and a **TEDL Ver. B1** monitor. Leave **Network ON** on TED1. Set **TOWER OPTIONS → Live relay ON** on TEDL and exit test mode. Run `python pine_link.py --t5dr-live`, then start a two-player **VS** match on TED1 (a P2 challenge works). Look for **LIVE** on TEDL. Several TED1 cabinets may share one TEDL monitor. Each needs its own PINE slot. Only one match is shown at a time (multi-cab verified offline), and the TED2 export cabinet does not send the feed. [Dongles, boot files and monitor setup](games/tekken-5/t5dr-live-relay.md)

## Retail PS2 games (PCSX2)

Use the same supported disc revision on both consoles and the ordinary hub. Configure controllers separately in each emulator.

| Game and supported build | What to set or select on both consoles | How to recognize success |
| --- | --- | --- |
| Time Crisis II, USA SLUS-20219 | Enter **Arcade** on both. Wait for LINK, select **LINK** on both, then **Story Mode** on the first console. | The relay establishes nodes 0 and 1 with readiness 3. The LINK menu identifies Keith (left) and Robert (right). [Retail setup](../README.md) |
| Time Crisis 3, USA SLUS-20645 or JP standalone SLPS-25290 | Match the regional build. Enter **Arcade**, wait for **LINK**, select it on both, then choose **Story Mode** on the first console. The JVS checkbox above applies to the arcade game. | LINK becomes selectable on both. JP standalone support is experimental. [Retail setup](../README.md) |
| Silent Scope 2, USA SLUS-20243 | In **Options → System Settings → Link ID**, set **Player1** on one and **Player2** on the other. Recheck after boot. Select **Linked Play** and the **same game mode** on both. | A duplicate-ID warning calls for correcting the saved IDs. In linked Story mode both players enter the same mission with distinct perspectives. [Tester guide](games/silent-scope-2/ss2-experimental-testing.md) |
| Gran Turismo 3 A-Spec, USA PBPX-95503 v1.10, CRC 8AA991B0 | Enter **Arcade → i.LINK Battle** on both. Once paired, choose **Compete**, course, car and settings. | The hub prints **GT3 TOPOLOGY written** for each and the games show **Console ID 1** and **Console ID 2** automatically. [Relay guide](games/gran-turismo-3/gt3-pine-relay.md) |
