# PiNE.LINK attach messages

Codes 1–3 are implemented for Cobra, TC3, TC4, RRV and PS2 TC2/TC3 in `START_NATIVE.cmd` ([native attach flow](../games/cobra/cobra-native-attach.md)).

Start PiNE.LINK first, then start each cabinet normally. An attach failure is reported as:

`PINE.LINK CONNECT FAILED. CLOSE AND RESTART GAME TO TRY AGAIN. (CODE n)`

| Code | Meaning |
|---|---|
| 1 | The game has already started networking; the startup hook window was missed. |
| 2 | The original game code, VM identity, or installed hook could not be verified. |
| 3 | The link's working memory area or its margins were not empty. |

Close the game and start it again. PCSX2x6 v0.2.22 System > Reset leaves Cobra on a black screen even without PiNE.LINK; loading a save state also skips the required startup window. If the two cabinets use different games or Cobra/RRV/TC3 revisions, restart with matching games and revisions. TC3 also prints a one-time hint if a cabinet's LINK AS side or CABINET setting is wrong for its port ([TC3 native](../games/time-crisis/tc3-native-ilink.md)). PS2 TC2 and TC3 word the step as `HARD RESET GAME TO TRY AGAIN`: PCSX2 System > Reset (or restarting the game) reloads the disc and is hooked again ([PS2 TC2/TC3 native](../games/time-crisis/tc-ps2-native-ilink.md)). Close other PINE clients before starting the experimental attach flow.
