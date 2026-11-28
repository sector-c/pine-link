# GT3 stock two-console callback/worker binding attempts: negative qualification

2026-11-28 UTC. Both trials were **disposable** stock PCSX2 2.9.129 EE-recompiler instances on the original GT3 USA v1.10 ISO. No original game image, emulator binary or private BIOS was modified or committed.

## Technical setup

Two further independent pairs (PINE 28062/28063 and PINE 28064/28065) started from fresh profile directories. The checked host-managed allocator reserved independent, 64-byte-aligned 32 KiB blocks inside each guest's original GT3 heap. The native-owned 1,600-byte adapter code was loaded, and each guest's exact original SIF call sites were validated and patched under pause:

- Two real driver PFIM CallRpc redirects at 0x0026E8F0 and 0x0026EBF0; nine other original driver SIF calls went through audited original-target pass-through landings.
- **Three additional original-code integration words** independently checked and modified under pause: original PFWE callback-address construction at 0x0026E4F4 and 0x0026E50C, plus the original native-binding JAL at 0x00102AC8 redirected to the relocated \`native_bind\` routine.
- A continuously attached single-writer PFIM responder was attached while both VMs remained paused and their PFIM slots idle. Both VMs then resumed together. Worker observation sampled mailbox proof +0x00/+0x04/+0x08/+0x10/+0x14, accepting worker readiness only when magic 0x504C4E4B, ready=1 and heartbeat progressed.

The code and host binding remained experimental, without original PFIS/PFWE network routing or an automatic native free. The original CallRpc and callback/worker sites were not installed in ordinary save games.

## Observations

- **28062/28063**, 150-second window: original GT3 remained running and the PFIM host reported no fault. The game did not reach I.LINK Battle, because manual navigation returned to title during the long intro. No native worker magic or heartbeat appeared; no genuine PFIM request was published. Both disposable VMs were terminated; **no same-session native free** was claimed.
- **28064/28065**, 240-second window: repeated the same checked installation and attached-host setup, with longer automated menu navigation. Original GT3 presentation consumed most of the bounded run under software rendering; scheduled Arcade selection commands occurred before the relevant menu became available. Again both games ran without a host fault, but no original i.LINK control requests or native worker ready/heartbeat were observed before the deadline. Both disposable VMs were terminated.

**Interpretation:** The three additional original EE hook words are **statically verified and can be installed while paused**, but these particular runs did **NOT** exercise the \`native_bind\` entry, prove thread creation, prove PFWE injection, or verify game multiplayer. The zero heartbeat is an *unexercised menu/entry path*, not evidence that worker code failed.

The prior **28060/28061** trial is the separate positive result: six real GT3 PFIM acknowledgements on **each** simultaneously running console with a continuously attached host. Those runs did **not** include the three callback/binding modifications and remain PFIM-only.

## Next gate and containment

To qualify the complete protocol, the next trial must reach the real i.LINK Battle menu after installing all **14** original driver/callback/binding words, show the original game's \`native_bind\` actually executing, show native worker readiness/heartbeat, then deliver the \`RpcBus\` STATUS and MESSAGE callbacks and original PFIS 124-byte/992-byte frame traffic. The new research-only \`full_resident_host.py\` models that host-side transition but has **not passed a real GT3 PFIS/PFWE session**. It never auto-installs, resumes or frees guest memory and must remain excluded from the production registry.

A PCSX2 process terminating reclaims the arena; neither trial demonstrated safe live hook restoration and native free in the same session, nor EE recompiler coherency after arbitrary original code redirection. Do not downgrade these missing gates because a simple PFIM responder stayed attached.
