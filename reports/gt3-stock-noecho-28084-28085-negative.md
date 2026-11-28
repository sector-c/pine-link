# GT3 no-echo PFWE test 28084/28085: inconclusive due original Arcade presentation

2026-11-28 UTC. A fourth disposable stock-PCSX2 2.9.129 EE-recompiler pair was launched using the exact same full 14 original EE i.LINK integration hooks and native heap reservations as the previous 28082/83 experiment. Each original USA v1.10 guest had its own 32 KiB allocated arena; original game images were untouched. The continuously attached PFIM host and native PFIS mailbox observer monitored both.

To investigate the previously observed ~3,100-message PFIM/PFWE circular broadcast, the research harness was changed to **stop automatically forwarding every received PFIM control as another PFWE MESSAGE**. Instead, it scheduled at most **one** 12-byte PFWE MESSAGE for each guest after both native workers became ready and a single STATUS topology was consumed. No code or memory was hot-freed in the experiment.

The test ran its bounded 240-second window but **neither guest got through GT3's long software-rendered Arcade introduction into I.LINK Battle**. The actual host request counters were **PFIM [0,0], PFIS [0,0]**; no native worker was started because the game never reached the intercepted call. There were no known mailbox errors, guest poison or partial PINE writes. Both disposable PCSX2 processes were terminated.

This is **not** evidence that echo suppression succeeds or fails in a real game setup. The previous 28082/83 full driver experiment proved original I.LINK Settings reachability but was flooded with identical PFIM/PFWE messages and saw zero PFIS frames. The causal question remains open until a no-echo or identity-aware bounded relay is tested after both consoles enter that same game state.

Next experimental change: reduce original Arcade intro timing variance by pausing one stock emulator while advancing the other's menu, then switch, then resume both together at the i.LINK boundary with the host always resident. The on-screen Compete selection must be observed, not inferred from an input command.

No ISO, BIOS, emulator binary or other proprietary artifact is committed.
