# Cobra card ownership panel: first live shot probe

## Scope and configuration

Tested the user-supplied Cobra EX (CBR2) on the supplied stock PCSX2x6 v0.2.22 Linux build, using a disposable cabinet profile. The card reader completed its original initialization handshake over the existing PiNE.LINK lease. GunCon2 mouse trigger, pedal and coin inputs were functional. The operator setting CARD R/W was initially NONE; it was changed to ON through the original service menu and persisted through a cold boot.

This checkout removes the JVS Start insertion implementation. The bundled CLI defaults to manual insertion; explicit automatic mode remains available. No gun-based insertion is enabled during this experiment. The inventory was empty, so no saved-card load was attempted.

## Observation

The ownership prompt displayed the YES/insert-card panel on the left and NO on the right. Before the test shot, the original reader command 0x33 was already active and returned R/P/S 30 30 33 followed by 30 30 34 (waiting). The test shot was aimed at the card illustration inside YES. The screenshot after the shot shows the crosshair over the illustration with eight seconds remaining. The panel remained visible; there was no new reader command or observed departure from waiting attributable to that shot.

The attempt to shoot NO occurred after the ownership countdown expired and the subsequent purchase screen appeared. It is not a valid same-screen control. No conclusion about an internal UI hit callback can be made from the screenshot or UART log alone. The left panel may be an informational graphic, or it may accept a hit without an assigned action. A native hit event, if any, has not been identified.

Relevant reader log:

```
OWNER_CARD_CMD profile=cobra.ex op=0x10 bytes=9
OWNER_CARD_RPS profile=cobra.ex op=0x10 R=30 P=30 S=30
OWNER_READER_HANDSHAKE verified cobra.ex
OWNER_CARD_CMD profile=cobra.ex op=0x33 bytes=11
OWNER_CARD_RPS profile=cobra.ex op=0x33 R=30 P=30 S=33
OWNER_CARD_RPS profile=cobra.ex op=0x33 R=30 P=30 S=34
```

## Conclusion

A shot at the YES card panel does not inherently start physical card insertion in this trial. Detecting a native UI hit or a fresh trigger event with aim inside the panel while the exact ownership state is active remains a candidate, not a qualified feature. The reader waiting state alone is insufficient because service-mode reads also wait for a card. Keep manual insertion available and do not enable a gun-based default until the EX/JP screen identity, hit or trigger evidence, NO/outside negative controls, and saved-card end-to-end cycle are verified.

Regression result after the Start removal: 224 tests passed. The existing card-event log fixture was corrected to write real line breaks. Windows/JP live testing and a full saved-card gameplay cycle were not performed in this probe.
