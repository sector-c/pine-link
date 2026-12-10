# PiNE.LINK attach messages

Codes 1–3 are implemented for Cobra in `START_NATIVE.cmd` ([Cobra attach flow](../games/cobra/cobra-native-attach.md)). TC4 automatic attach is not implemented yet.

Start PiNE.LINK first, then start each cabinet normally. An attach failure is reported as:

`PINE.LINK CONNECT FAILED. CLOSE AND RESTART GAME TO TRY AGAIN. (CODE n)`

| Code | Meaning |
|---|---|
| 1 | The game has already started networking; the startup hook window was missed. |
| 2 | The original game code, VM identity, or installed hook could not be verified. |
| 3 | The link's working memory area or its margins were not empty. |

Close the game and start it again. PCSX2x6 v0.2.22 System > Reset leaves Cobra on a black screen even without PiNE.LINK; loading a save state also skips the required startup window. If the two cabinets use different Cobra revisions, restart with matching revisions. Close other PINE clients before starting the experimental attach flow.
