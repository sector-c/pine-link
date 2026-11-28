# GT3 P0 issue #15 — first-PFIM topology ordering live candidate

Date: 2026-11-28. **Research candidate only; not public-release qualified.** Prior selective early-STATUS publication alone failed first native entry (see gt3-p0-topology-experiment-live.md). This experiment adds a bounded host-side hold on each console's first **genuine** PFIM control completion until its **own** native EE status reports the connected cohort.

## Mechanism

On GT3 USA 1.10, native \`runConnectPage\` calls \`sendKey\`, immediately reads \`pdi1394_get_status\` and invokes \`updateTopology\`. The late native callback worker is started on the first PFIM call. Merely publishing STATUS early does not force the worker to finish processing that callback before GT3's first topology read. The new gate holds the original, exactly-once PFIM completion and allows each ready worker to receive its initial STATUS. It releases the real completion after reading \`nodeCount\` at \`0x004AB238\` and \`nodeMask\` at \`0x004AB23C\` matching the real cohort. No fake callback, native topology writes, game-state injection or automatic menu input. A bounded two-second fallback releases the original completion but **does not qualify as a successful startup**, and is separately counted. A topology reset while a completion remains held faults the disposable session without replay.

The source change is opt-in: \`FullResidentHost(..., gate_first_pfim_until_topology=False)\` and the regular \`MailboxHost.completions_for\` behavior remain unchanged. The flag requires early STATUS qualification. The managed installer/production CLI does **not** enable the flag.

## Trial A: host-only disposable harness

Original GT3 USA 1.10, stock PCSX2 2.9.129 Linux, two privately owned PINE Unix endpoints, real BIOS and ISO, managed late-PFIM callback worker, Xvfb and original menu controller input. The live harness monkeypatched PFIM-completion retrieval and STATUS eligibility, but did not modify normal guest frame/role state.

| Peer | First PFIM held | STATUS published | Native count/mask ready | PFIM released | Timeout |
| --- | ---: | ---: | ---: | ---: | --- |
| 0 | 203.352654 s | 203.353902 s | 203.372802 s | 203.372812 s | No |
| 1 | 203.373230 s | 203.354793 s | 203.373263 s | 203.373269 s | No |

Both consoles reached i.LINK Battle Settings on their **first** native entry. Zero reset PFIMs. Native leader/follower role and course/class/car/transmission selection succeeded. Both entered actual same-track racing, one driver and one Broadcast viewpoint. Retained live checkpoint: **834/834 PFIS completions**, zero failure/future/cancelled frames, zero RPC timeouts, both workers ready. Controlled disposal of active race: exit codes **(0,0)**, no forced slots, no hot free, cleanup_failed false.

## Trial B: source implementation, fresh cold boot

Independent stock PCSX2 2.9.129 processes and original USA 1.10, fresh managed launch. The test harness used a constructor wrapper solely to enable the **new source** \`FullResidentHost(..., gate_first_pfim_until_topology=True)\`, not a monkeypatch of host completion dispatch. Initial first PFIMs held at about **151.167 s**; native topology readiness/release at **151.190 s**. Gate stats: **2 waits, 2 ready releases, 0 timeouts**. Both original consoles reached settings on their **first** entry, then course selection and real on-track two-console gameplay. Generation stayed **0**, no native reset requests. Retained frame checkpoint: **351/352 PFIS completions**, failure/future/cancelled **0/0/0**, RPC timeouts **0/0**, both native workers ready. Normal end of disposable host: exit codes **(0,0)**, forced_slots=(), transport_release_error=None, cleanup_failed=False.

Both runs used normal guest menus for selecting i.LINK and setting up the race. Neither demonstrates two independent simultaneously controlled racers, a full normal race finish, or post-PFIS membership change.

## Tests and remaining release gate

Six new focused tests cover default-disabled behavior, held/released genuine first completion, per-peer isolation, bounded fallback without native topology writes, terminal generation change, and invalid configuration. Local extracted-source regression **701 passed, 9 skipped, 156 subtests passed**. Source implementation code blobs were verified against the local tested files. Native \`updateTopology\` instruction timing itself is not directly instrumented, so the causal interpretation remains a well-supported hypothesis rather than a unique root-cause proof.

**Two experimental cold first-entry successes; 0/20 release-path-qualified cold sessions.** More cold boots with staggered inputs and both Compete/Compete and Compete/Broadcast, controlled failure/timeout tests, actual supported CLI qualification, and platform testing remain necessary. Do not merge into main or close issue #15 merely on these two successes.

Evidence archive: \`GT3-P0-first-PFIM-topology-gate-evidence.zip\`, SHA-256 \`c02658be7d27071c4ac8beb375e0d5165b36508e2928a6f13d6f7e4d911f872b\`. No original game ISO, BIOS, emulator binaries or memory cards in archive.
