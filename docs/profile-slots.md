# PiNE.LINK profile slots: four indicator lights, 15 saved configurations

**Initial Cobra EX/JP implementation only.** This command prepares a saved
private cabinet group; it does not select a GUI slot, launch a game, enable a
relay, modify any source installation, or qualify Windows gameplay.

Four indicator lights encode a binary slot number, least-significant bit first:

| Slot | LED 1 (1) | LED 2 (2) | LED 3 (4) | LED 4 (8) | Meaning |
|---|---|---|---|---|---|
| 00 | Off | Off | Off | Off | Automatic discovery; **never a saved profile** |
| 01 | On | Off | Off | Off | Saved profile 01 |
| 03 | On | On | Off | Off | Saved profile 03 |
| 08 | Off | Off | Off | On | Saved profile 08 |
| 15 | On | On | On | On | Saved profile 15 |

Other slots use ordinary 4-bit binary, not one-hot display. The slot number is
**not** an emulator cabinet ID, PINE network port, or game protocol ID.

## Create a profile

The directory defaults to `profiles/` beside `pine_link.py`, with each saved
configuration under `profiles/01` ... `profiles/15` (leading zeros are part of
the persisted names). You can choose another root with
`python pine_link.py profile --root PATH create ...`.

From the PiNE.LINK folder, with **both source emulators closed**:

```powershell
python pine_link.py profile create 01 `
  --game cobra-ex --label "Cobra EX Pair Play" `
  --emulators "C:\Emulators\PCB1\pcsx2-qt.exe" "C:\Emulators\PCB2\pcsx2-qt.exe" `
  --manifest "D:\Arcade\NM00021E.acgame" `
  --preview
```

The preview validates original game assets, dongles, SRAM, BIOS, CHD and source
emulator paths without creating files. To prepare the slot, replace
`--preview` with `--confirm-inactive`. This performs the original Cabinet
Manager's **checked, copy-only** preparation and writes `profile.json` **last**:

```
profiles/
  01/
    profile.json
    pine_cobra_ex/
      pine_session.json
      pine_cabinet_pcb1/
      pine_cabinet_pcb2/
  02/ (not created until requested)
  ...
  15/
```

The private cabinet group contains independent emulator copies, PINE settings,
separate original-dongle copies and complementary, independently writable SRAM.
Original media may remain external and shared read-only. `qt.conf` and
`QTPlugins` are preserved by the Windows Qt packaging fix. An existing or
partially prepared slot is **never overwritten** or automatically deleted.
The operation intentionally refuses damaged or mismatched source assets.

For alternate original CHD locations use `--media PATH`; for independent PCB2
calibration source manifests use `--manifest-pcb2 PATH`. For independent local
PINE listeners use `--ports PORT1 PORT2`. The profile saves the selected source
locations as informational resource references, but relocating them later
still requires separate validated rebinding: arbitrary profile editing is not
currently an enabled operation.

## Inspect saved slots

```powershell
python pine_link.py profile list
python pine_link.py profile list --json
python pine_link.py profile show 01
```

`list --json` provides stable readable slot records for the future PiNE.SOL
GUI. A failed preparation leaves the slot marked `incomplete`, not a playable
profile. Do not delete partially initialized cabinets or pending-run markers
just to reclaim their slot. Troubleshoot first, and prepare in another free
slot while keeping the failed directory for diagnosis.

## Launching and profile selection (future integration)

Creation **does not start the emulators or activate a game**. Continue to use
the existing explicit Windows Cabinet Manager read-only qualification:

```powershell
python cabinet_launch.py --group ".\profiles\01\pine_cobra_ex" --confirm-experimental-launch
```

Only after that succeeds should an operator separately consider the existing
explicit experimental Cobra relay. No game can be automatically enabled for
writable memory access simply because a profile was created.

The planned GUI will load a chosen slot, indicate its 4-bit value and validate
its saved game profile before connection. **CLEAR** returns to slot `00`
(automatic protocol discovery, all four lights off) without deleting any
saved profiles. Atomic slot selection, a persistent location-rebinding editor,
GT3 preparation, TC2/TC3 preparation and managed profile activation remain
separate future integrations and are not claimed by this initial CLI.
