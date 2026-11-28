# GT3 stock 1.10: scoped SIF pass-through live checkpoint (2026-11-28 UTC)

Branch: research/gt3-dynamic-install. Scope: disposable **stock** PCSX2 2.9.129 EE recompiler; user-supplied original USA 1.10 ISO (PBPX-95503, CRC 8AA991B0). **This is not a production installer or a linked race.**

## Fresh session 28041

A separate profile, local PINE socket and virtual display were used. The prior research-only one-shot \`malloc\` bootstrap (a temporary unowned staging buffer) invoked the original GT3 native \`memalign(64,32768)\` and obtained **0x009579C0**. PINE confirmed the allocator Rep at 0x00957980 had allocated markers \`0xffffffff/0xffffffff\` and successor \`0x0095F9C0\`.

The disposable process paused the EE VM, restored and read-verified the bootstrap's original \`malloc\` instruction and staging buffer, then wrote the original-SIF **pass-through** landing code into the allocated arena. It required all eleven GT3 i.LINK driver JAL words to match the unmodified USA 1.10 source before patching. It installed all eleven pass-through JALs while paused, read-verified them, and resumed the original game. Each landing increments an independent counter in the owned mailbox and tail-jumps to the **original** \`sceSifCallRpc\` or \`sceSifCheckStatRpc\` function, preserving return address and call arguments. There was **no replacement by the PiNE.LINK network relay**.

The original GT3 menus were navigated with virtual keyboard input to Arcade Mode → I.LINK Battle. Four original GT3 native driver SIF sites executed:

| Driver site | Original function | Count |
|---|---|---:|
| \`0x0026E8F0\` | CallRpc | 1 |
| \`0x0026EBF0\` | CallRpc | 1 |
| \`0x0026E8AC\` | CheckStatRpc | 1 |
| \`0x0026EBB4\` | CheckStatRpc | 1 |

All other seven counters were zero during this bounded menu path. **Installed 11/11 does not mean exercised 11/11.** The game still reported running and the original identity through PINE.

After the menu observation, the process paused the VM, verified all eleven pass-through JALs had not been altered by an unexpected writer, restored all eleven original SIF JALs, and verified all of them twice: while paused and again after the VM resumed. The original bootstrap JAL word was also confirmed restored. The disposable PCSX2 process and X display were terminated.

### What was not proven

- The native-owned **32 KiB allocation was NOT freed in that same session**. Its original allocation header was still marked allocated before restoration; an active or scheduled driver might retain a callable reference, so freeing it solely on a host-side pause would risk execution of freed code. It was reclaimed only by terminating the disposable VM. There is **no successful hot-uninstall claim** from this test.
- No original GT3 i.LINK PFWE hardware callback was suppressed and no 11-site network-RPC replacement was attempted in this session.
- The one-shot allocation bootstrap still used a temporary game buffer without proven exclusive ownership. PINE's standard API provides memory reads/writes but no supported atomic guest function invocation, so the current proof cannot become a production-safe bootstrap merely by checking that buffer is zero.
- A pause plus instruction readback is not a general EE recompiler instruction-cache synchronization guarantee. This test only establishes that the observed bounded path ran through the counted trampolines and continued after restoration.
- No simultaneous two-console gameplay, frame exchange between real GT3 sessions, race completion, repeated menu reentry with same-session native free, or disconnect recovery was verified.

## Independent earlier workspace traces, not repeated in 28041

The supplied research workspace additionally contains:

- \`runtime-hook-observer-28035/real-pfim-attempt.json\`: one real game-generated **synchronous PFIM** redirected to the native-owned \`rpc_call\` and acknowledged by a host; the guest consumed the completion; all original driver JALs restored. Native free unverified.
- \`runtime-hook-observer-28037/pfim-reuse.json\`: two real original-game PFIM call sites routed to the adapter; seven sequential real requests, including alternating selectors 0 and 0x40000000; host acknowledgements published and the optional next-call auto-retirement was observed; original JALs restored. Native free unverified.
- \`runtime-hook-observer-28032/observer-final.json\` and \`28033/observer-final.json\`: four pass-through site counters observed in interpreter and recompiler respectively; no native same-session free.
- \`runtime-hook-observer-28034/postrestore-final.json\`: 11/11 restored and still original after resume, counters did not increase further; no same-session free.

All source and evidence were inspected locally. No proprietary binaries, BIOS, ISO, or private emulator save files were committed.

## New fail-closed implementation

\`research/gt3/hook_transaction.py\` introduces a guarded scoped instruction transaction: exact identity/revision, **paused** VM status, exact eleven original sites, two preflight reads, explicit disposable-only opt-in, one-word write/readback per site, and rejection on any third-party word or uncertain rollback. It does **not** resume, reconnect, synchronize the JIT, free native memory, or claim safe installation. Tests cover partial writes, unknown code words, third-party site substitutions, and attempts to restore while running.

\`research/gt3/sif_passthrough_plan.py\` bridges the existing \`sif_passthrough.manifest\` machine-code audit to that transaction and never treats an offline built ELF as live ownership or execution evidence.

## Next release-blocking gate

A production-safe GT3 menu integration needs an **exclusively owned executable bootstrap entry** and an atomic/synchronized EE patch path, followed by native game lifecycle quiescence, real PFWE callback suppression and injection, an independent thread reaper, restoration of every game hook, and native free verified before menu reentry. The current stock PINE read/write interface does not supply guest-function invocation or guaranteed JIT invalidation. A production design must first provide a supported guest entry/invalidation mechanism or prove a safe original game callback path. More readbacks alone do not close this gap.
