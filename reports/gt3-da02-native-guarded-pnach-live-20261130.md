# GT3 DA02: native guarded `.pnach` staging and activation live experiments

**Date:** 2026-11-30. **Scope:** original GT3 USA v1.10, unmodified stock PCSX2 2.9.129 Linux, one independently launched disposable test VM per trial. No Cabinet Manager, no change to production managed relay, no direct PINE installation writes. **Not production installation authorization.**

## Motivation: unguarded live staging was not reliable

The separate [unguarded two-phase counterexample](gt3-da02-live-hotpatch-counterexample-20261130.md) applied and read back 695 stage words and 14 hooks but GT3 subsequently stalled before native i.LINK; the stock emulator logged 50 EE TLB misses beginning with the first F9 stage. This did not establish a specific root cause, but showed readback was inadequate proof of safe guest execution.

The revised experiment leverages stock PCSX2's native `patch=1` (VSync) and PlayStation 2 extended conditional patch syntax. All condition reads and writes take place on the PCSX2 EE CPU thread inside its patch/VSync call, **not** through PINE memory-write commands. The guest's IOP and allocator lifetime are not proven quiescent, and patch phases remain separate.

## Stage preconditions and negative test (PASS)

A read-only strict prepared plan identified the original 14 EE hook words, EE code signatures, unlinked i.LINK watch tuple, 11 expected guest heap metadata words, a zeroed candidate arena and mailbox, and the staged adapter's first instruction at the candidate base. A `patch=1` extended-code program encoded **43 original u32 preconditions** as **87 halfword conditions** for each guarded chunk. The 695 proposed words were split into bounded chunks with PCSX2 conditional skip counts no greater than 255. The candidate's **first instruction** was written last as a one-shot completion marker. The guard checked the expected zero marker each VSync so completed chunks would not silently replay after successful staging.

On a disposable GT3 VM the harness deliberately wrote `0xD00DF00D` into the **inert candidate first instruction** using a separate native F9 patch (no original game hooks installed). It removed and disabled that test patch, then loaded the full guarded 695-word stage while the marker was wrong.

**Observed:** the marker remained mismatched; the entire remainder of the candidate image was still zero; all 11 allocator words retained their originals; and all 14 GT3 original hook sites retained their original instructions. The harness removed and disabled the guarded patch, explicitly restored the marker to zero via a separate F9 data patch, removed the restoration patch and rechecked that the code arena, allocator metadata and original hooks were untouched. The VM remained alive until explicitly disposed; emulator/hub/Xvfb exited **0/0/0**; success marker recorded.

This is a narrow **fail-closed admission test for one controlled precondition mismatch**, not proof that every possible allocator race, multi-chunk partial failure or reset is safe.

## Guarded 14-site native hook activation, negative then positive (PASS)

A new disposable run first completed the 695-word **guarded stage**, verified all bytes/allocator readbacks and kept the guarded patch loaded over additional VSyncs. The staged image remained exact before F9 disabled the staging patch.

The activation phase contained **18 u32 preconditions** encoded as **36 halfword conditions**: all 14 exact original hook sites, two existing native adapter instruction words, the original registered PFWE server handler and a zero guest-build generation marker. These guarded **14 site writes** fit within one EE CPU-thread VSync callback, with a modified first hook disabling subsequent reapplication.

The harness deliberately changed the already-staged but *not yet hooked* adapter's first word to `0xD00DF00D` through native F9, disabled that patch and attempted the guarded 14-site activation.

**Negative observation:** all 14 original GT3 hook words remained intact. The first adapter word was then explicitly restored through native F9, the entire staged native image was read back and verified, and the guarded activation was applied again.

**Positive observation:** all 14 installed code words matched their exact audited values; the second patch was removed and disabled through F9. This did **not** require PINE guest installation writes.

## Guest execution and PFWE baseline (PASS)

The actual game entered **Arcade Mode → i.LINK Battle** using normal inputs. GT3 registered the resident handler `0x00AFC790`, reported handoff=1, worker ready=1, guest thread ID 24, and fresh experimental generation `409904306`. The worker heartbeat increased **33 → 111**.

Only **after installation** did the external test client publish one synthetic two-member native STATUS callback using the preexisting PFWE mailbox/ACK implementation. The guest returned generation-bound **ACK ID 1**, fault **0**, and an idle callback slot. The original GT3 76-byte native status block **exactly matched** the published payload. No multiplayer second physical VM was claimed.

The initial PINE observer disconnected. A different PINE client found the same live resident handler, generation and heartbeat **238**. It too disconnected while stock PCSX2 was running. The separate disposable test supervisor then terminated its own three processes, with exits **0/0/0**.

A separate guarded-positive trial also reached native PFWE STATUS ACK and disconnected safely. The opt-in resident adapter and its verified PFWE, ACK and replay-rejection logic were **not modified**.

## Boundaries not established

- Original GT3 heap ownership/quiescence across stage and activation, and guest IOP concurrency exclusion.
- Fully transactional all-or-nothing **695-word** allocation and image staging (guarded chunks still have separate VSync boundaries and different external preflight time).
- Authenticated VM-reset/save-state epoch and fail-closed handling of a reset between chunks or phases.
- Hot free/deinstallation and safe rollback of partly modified native guest code on any fault.
- Recovery of **in-flight** PFIM/PFIS/PFWE requests after an unexpected disconnect, or exactly-once semantics across a host restart.
- Unattended safe installation on user-owned non-disposable stock PCSX2 or actual **two-emulator multiplayer**.

**Conclusion:** Guarded `.pnach` stage and hook activation have actual positive and negative **stock emulator execution evidence**, making them materially stronger candidates than unguarded VSync patching. This remains research-only. Preserve the working PFWE implementation; keep **PR #38 draft** until guest-owned allocator commitment, reset/recovery and non-owning failure safety are qualified.

### Evidence

Exact test scripts, live stdout and stock-emulator logs (no ISO/BIOS/emulator binaries) in `gt3_da02_stock_guarded_install_evidence_20261130.zip`, SHA-256 **f258e69113820411b401e4cad9808c2cfb165ba078e3acb1f489324935ac27c0**.

- Stage negative script SHA-256 `e2302c18b30d1e71685194f659095546e418467f493c3040fc7768c9ab5c8b71`; log `00fd8de1192d32d02d65f87e1fdfd7afce613e2d3f94a89b4b2606922878500a`.
- Hook negative/positive/native PFWE script SHA-256 `3f7bda317eda6cebe0826e79fa2bba6b358a987d16324ac995e8d47a7c694e7c`; log `3e1e9c7cf8746584f3fc2a8ccb122645b83e6cf96ac78ba5bf67f515d0e92cf8`.
- Guarded stage/native ACK success script SHA-256 `9b81034f7fa12fecfa43953efbf5595b90cebf01f92c2241f94d65de94efda21`; log `8157cd9436e22aa25b3ed5779c5c341145327a9b14d6aa4f544625e1a46c8629`.

The harness used disposable process ownership only for failure containment; the complete staged guest was installed through supported native patch writes, with PINE guest installation writes deliberately disabled. Any successful run is not a general reliable execution-ownership contract.
