# Cobra EX: original card ownership UI selection and trigger trace

## Qualification

Original CBR2 EX, supplied stock PCSX2x6 v0.2.22 Linux build, local disposable cabinet, PiNE.LINK manual-insertion checkout. Genuine reader initialization and original 0x33 WAITING (R/P/S 30/30/34) were logged before interaction. The test did not queue a card. The saved-card library was empty. Original program bytes were fingerprinted and the extracted EX and JP ELF hashes matched the prior research. Read-only local emulator shared-EE-memory captures were used while the reader retained its PINE lease; the new UI fields have not yet been sampled through the PINE worker itself. No new executable patches or insertion behavior were enabled.

## Confirmed EX signals

| Field | Original EE location | Observed meaning |
|---|---|---|
| Native phase | 0x0075E690 | 28 on the ownership prompt; 29 then 30 after NO |
| Shared UI selection | 0x0059A8F8 | 1 = left/YES; 2 = right/NO |
| Processed gun X/Y | 0x0059B040 / 0x0059B044 | Game-space positions; lagged shortly after pointer movement |
| Active input pointer | 0x0059B410 | 0x00CE8CB0 in the recorded run |
| Current switches | active input pointer + 0x12 | 0x0800 while gun trigger held |
| Pressed edge | 0x0059B418 | 0x0800 on initial gun press, then cleared during hold |
| Released edge | 0x0059B414 | 0x0800 in earlier captured release sample |

Fresh same-screen trace: YES settled at game aim (171,257), selection 1, phase 28. Initial trigger sample: current=0x0800, press=0x0800. Subsequent held samples retained current=0x0800 and cleared press. Phase remained 28 through release; screenshot shows enlarged YES and the shot crosshair. NO settled at (465,257), selection 2, phase 28. Initial trigger sample: same mask and press edge. Next samples showed phases 29 and 30; ownership countdown disappeared and the reader subsequently sent 0x80 eject. The 24 scalar samples are in cobra-card-ui-trace-ex.csv. No raw guest memory, card data or original binary bytes are distributed.

## Static cross-check

EX original 0x002F9D30 computes switch press/release edges. The active input pointer is GP-0x6AE0, pressed edge GP-0x6AD8 and released edge GP-0x6ADC, with GP=0x005A1EF0. Original 0x002F9FA0 returns the press edge; 0x002F92F0 maps gun trigger 0x0800 to 0x2000 for menu handling. Numerous menu routines store 1/2 at GP-0x75F8 and call 0x00203400 when the selection changes; that routine invokes 0x001FDC30 with argument 1. This supports the reported hover sound correlation. Some shared menu handlers use X regions 1..309 and 331..639, preserving selection in the middle. The exact phase-28 handler and its aim eligibility rules still need independent identification, so these generic regions are not a qualified ownership hitbox. The aim flags at 0x0059AFA8 / 0x0059AFAC were 0/1 in the trace; do not assume a generic validity routine applies to phase 28.

JP static candidates: GP=0x005A20F0; same GP-0x75F8 menu selection yields 0x0059AAF8. Independently disassembled input accessors 0x002FA0E0/0x002FA0F0/0x002FA120/0x002FA130 show input pointer GP-0x6AD0 (0x0059B620), current switches pointer+0x12, press GP-0x6AC8 (0x0059B628), release GP-0x6ACC (0x0059B624). This is not a live JP qualification. A uniform +0x200 offset from EX input fields would be wrong.

## Recommended next integration gate

Require authenticated supported revision, original current reader command 0x33 with delivered WAITING, phase 28 (EX), current native YES selection, an independently qualified valid current aim region and a fresh trigger edge. Do not infer a shot solely from a previously highlighted panel or an animation parameter. A short press pulse and asynchronous aim smoothing can make sparsely polled observations stale; sample through the existing lease, confirm coherent state, and consume a one-shot request only in the same read cycle. Preserve manual insertion, card locking, no-card behavior, NO cancellation, and automatic removal. Confirm service-mode exclusions and JP before any default change. This trace proves the signals are distinguishable; it does not qualify real saved-card insertion or guarantee that polling catches every shot.
