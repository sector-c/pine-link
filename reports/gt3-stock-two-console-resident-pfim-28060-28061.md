# GT3 stock two-console resident PFIM: original-game control traffic and host lifetime

2026-11-28 UTC. Research branch only; **not linked gameplay**.

## Method

Two independent, simultaneously running **stock PCSX2 2.9.129** EE recompiler VMs loaded the original unchanged GT3 USA v1.10 ISO (PBPX-95503 / 8AA991B0). Distinct private profiles and local Unix PINE endpoints **28060 and 28061** were used. The original ISO, emulator and private BIOS were not patched or committed.

Each guest was paused immediately after native heap initialization. Under strict stock-image and allocator checks, the host reserved an independent 64-byte-aligned **32 KiB** native-heap block at guest EE **0x004B2C80** in *each distinct address space*. This is the experimental **host-side allocator metadata transaction**, NOT a call to GT3's native \`memalign\`, and is not production-qualified. The verified 1,600-byte adapter/pass-through ELF was installed at the allocated base (SHA-256 of original linked code bytes \`9fa8f28d6ecf91c868b5b108f8ad44a685a6a737ca65ab70541f09ce4a70d807\`). On each guest, original i.LINK driver call-sites were checked and 11 instructions modified while paused: **two real PFIM \`rpc_call\` redirects** (\`0x0026e8f0\`, \`0x0026ebf0\`) plus **nine original SIF-preserving pass-through landing sites**. The host attached and verified both paused, idle PFIM mailboxes *before* resuming either guest.

The new \`research/gt3/persistent_pfim_host.py\` is a **single-writer, continuously polled, fail-closed two-peer service**. It validates exact original revision, the 11 installed instruction words, monotonic mailbox IDs and pending request shape for **both** consoles before any reply publication. It accepts only the two original PFIM control shapes independently observed earlier, writes result at mailbox+20 followed by reply ID at +24, never writes the guest-owned state word, and latches faults without reconnect or speculative clearing. It cannot be detached while a guest may still issue a call. The method \`close_after_guest_disposal\` explicitly requires supervisor confirmation that all VM processes were terminated, and never claims live native release.

## Trials

1. First managed two-VM run, 86 seconds, attached and stable but 0/0 requests because the automated controller sequence selected GT3 Simulation Mode instead of **Arcade Mode → I.LINK Battle**. The mistaken Start/Cross key mapping was corrected (PCSX2 keyboard \`Return\`=Start, \`K\`=Cross). Both disposable VMs were terminated. **No protocol success is claimed from this navigation failure.**
2. Second managed two-VM run, approximately 220 seconds, navigated both original games through the actual Arcade/i.LINK path with the host continuously attached. BOTH stock games independently generated and received acknowledgements for **six real PFIM controls**, twelve total:

| Peer | Request IDs | Original selector sequence | Successful host publications |
|---|---|---|---:|
| 28060 | 1..6 | 0, 0x40000000, 0, 0x40000000, 0, 0x40000000 | 6 |
| 28061 | 1..6 | 0, 0x40000000, 0, 0x40000000, 0, 0x40000000 | 6 |

Selector zero carried the game's real eight-byte control payload \`0x00000240,0\`; selector \`0x40000000\` carried no payload. Each VM's synchronous completions were consumed by the native game and successful NOWAIT publications remained eligible for guest-side retirement. The final resident host report had \`state=running\`, **6 delivered and 3 completed** per peer, **zero poisoned mailboxes**, no host exception or reconnect, all 11 instrumented site words still matched, and \`multiplayer_confirmed=false\`. The supervisor terminated both PCSX2/Xvfb processes at the end; their private guest memory was reclaimed by process shutdown, **not a same-session native free**.

## Important limits

**This is two stock games receiving independent real PFIM acknowledgements, not a multiplayer session between them.** There was no full native PFIS (124-byte source frames / 992-byte aggregates), PFWE event injection or native callback worker, actual connected i.LINK topology, joint race, reentry or save-safe uninstall. No claim is made that a 220-second service proves indefinite robustness. The host must stay alive for as long as hooks may be used; a timed responder exit previously poisoned a future real-game request. This experiment resolves that *specific* responder-lifetime failure, not native hot removal.

The next controlled integration needs a machine-verified full driver plan covering 7 original CallRpc sites, 4 original CheckStatRpc sites, the two native PFWE callback-suppression address words and the original binding JAL. These extra stock code sites were previously unqualified for live integration and must be verified individually before enabling a full PFIS/PFWE host. The **original SIF-preserving** sites are deliberately not described as network relaying.

There is no production GT3 protocol registry entry yet. This evidence is strictly for disposable research, with the original game image and emulator unchanged.
