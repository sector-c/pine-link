# GT3 US 1.10: relocated RPC adapter and worker lifecycle in stock PCSX2

Checkpoint: 2026-11-27/28 UTC. **Controlled live proof passed in interpreter and recompiler**, but **not** a normal automatic installer or connected multiplayer qualification.

## What was executed

Original USA 1.10 ISO and BIOS remained private and unchanged. The earlier original-code and PINE revision checks remained mandatory; disposable PCSX2 2.9.129 Linux AppImage profiles used compatibility patches disabled and independent local PINE sockets. Private ISO SHA-256: `0946bb943a766d0afe057fbff5aa96132b16a797f3e3edc985a3b6d2f3afee0e`; original `CORE.GT3` hash was verified against the research patch manifest.

The existing one-shot native `memalign(64,32768)` bootstrap was extended to call a test harness at **allocation + 0x800**, while the actual `guest/native_adapter.S` functions occupied **allocation + 0**. The adapter was assembled and linked separately for the newly returned **native-owned allocation address**. Its mailbox resided at allocation+0x1000, the EE worker stack at +0x3000 through +0x7000, and the PFIS receive test buffer at +0x7000. No game image or emulator binary was rebuilt.

The disposable test uses an inactive but **not independently owned** 1 KiB game buffer at `0x0049ED40` and one temporary original `malloc` instruction at `0x0026C3AC`. That is an important remaining safety limitation. The 11 original i.LINK driver RPC call sites were **not patched**. Instead, a guest test harness called the relocated adapter entry points directly.

## Real guest ABI checks

The guest executed the adapter's actual `rpc_call`, `rpc_check`, `callback_pump` and `native_ignore` functions. It observed:

- Malformed client `rpc_call` and `rpc_check` returned -1.
- Valid idle PFIM `rpc_check` returned zero.
- Valid asynchronous **PFIM** control request wrote an 8-byte payload to the native-owned mailbox. The host verified the request header and payload, published reply ID 1, and the guest consumed completion and returned its slot to idle.
- The host published a **PFWE -4** event with a 12-byte payload. The guest's actual callback pump invoked a test callback with selector `0xfffffffc`, payload length 12 and source node 1; the event state returned to idle.
- A valid asynchronous **PFIS** call submitted 124 bytes, the host published a deterministic 992-byte aggregate, and `rpc_check` copied it into a receive buffer inside the allocated arena. The first and last received words were `0xa5a50000` and `0xa5a500f7`, and the slot returned to idle.

This validates those function entry-point **calling conventions, mailbox request publication, asynchronous completion, frame copying and callback dispatch**, not actual native game menu wiring, original PFWE registration or network timing. All host replies were synthetic and deterministic.

## Cooperative EE worker and guest-side reaper

The same allocated adapter's **`native_worker`** was started with GT3's existing thread helper (`0x00269c30`), using the reserved 16 KiB worker stack. The new host first verified actual thread ID, magic, readiness and advancing heartbeat, with both RPC slots and callback mailbox idle, then wrote the optional stop request.

The guest supervisor yielded to the EE scheduler and called the retail syscall veneers:

1. `ReferThreadStatus` (`0x00285B60`, EE syscall `0x30`) initially returned **THS_READY = 2**, and eventually **THS_DORMANT = 16**. The worker's mailbox phase 3 by itself was never counted as termination proof.
2. `DeleteThread` (`0x00285A70`, EE syscall `0x21`) returned **13**, matching the worker thread ID in the tested BIOS.
3. A second `ReferThreadStatus` returned **0** and wrote zero into `ee_thread_status_t.status`: the previously dormant worker ID no longer described an active EE thread.
4. The host read the original instruction back at `0x0026C3AC` after restoring it, **before** authorizing the guest to return to the bootstrap and free the native block.
5. The guest called GT3's native allocator free and immediately captured the predecessor Rep header's before/after next and free-list words. This distinguished successful **native coalescing** from the misleading stale allocated markers left in the obsolete header. Without this guest-side snapshot, the game's resumed `malloc` could immediately reuse the block before PINE polled it.
6. The host finally restored/read-verified all original temporary 1 KiB staging bytes and terminated the disposable PCSX2 VM.

## Reproduced results

| Disposable trial | CPU mode | Native-owned 32 KiB | RPC ABI | Worker DORMANT → DeleteThread | Hook restored before free | Guest free-chain proof | Staging restored |
|---|---|---|---|---|---|---|---|
| PINE 28021 | EE interpreter | Yes | PFIM/PFIS/PFWE pass | ID 13, status 16 → deleted/status 0 | Yes | Yes | Initial run still lacked final cave restoration, fixed afterward |
| PINE 28022 | EE recompiler | Yes | PFIM/PFIS/PFWE pass | ID 13, status 16 → deleted/status 0 | Yes | Yes | Yes |
| PINE 28023 | EE interpreter, final | Yes | PFIM/PFIS/PFWE pass | ID 13, status 16 → deleted/status 0 | Yes | Yes | Yes |

Observed release proof, final interpreter:
`old_rep_prev=0x0092b510; old_rep_next=0x00933540; previous.next_before=0x0092b530; previous.next_after=0x00933540; previous free-list markers changed to 0/0x00996EC0`.
The recompiler final run showed the same kind of immediate native-chain coalescing.

The first PFIS harness attempt waited on `slot+0x24` instead of the correct `slot+0x18` reply-ID offset. The host supplied a valid PFIS completion but the guest was still waiting. The misread was corrected and the disposable guest terminated. Initial lifecycle trials also assumed `ReferThreadStatus` returned success zero and that `DeleteThread` returned zero. Live kernel observations showed **status-as-return** and **deleted-ID-as-return** in this BIOS; the corrected tests confirm the post-delete absent status instead. These are documented changes in the independent test harness, not arbitrary production ABI changes.

## Source and limitations

Reproducible research guest files:

- `guest/adapter_lifecycle_stage.S`: one-shot allocation bootstrap, jumps to owned+0x800 and records native allocator chain before/after guest free
- `guest/adapter_lifecycle_probe.inc.S`: PFIM/PFIS/PFWE and kernel reaper test code; **concatenate after the existing real `guest/native_adapter.S`** for each relocation
- Existing `guest/native.ld` and `guest/native_alloc_probe.ld`
- Existing separate `guest/native_adapter.S` with `GT3_COOPERATIVE_STOP=1`

The original allocator proof is still independent from the full normal game's menu lifecycle and uses a temporary unowned bootstrap buffer. An exact snapshot of the tested disposable Python launcher, source and successful log excerpts is available separately as an exported research archive. The repository CI only builds and verifies these guest pieces offline: it never launches PCSX2 or writes game memory.

**Not yet qualified:** game-side i.LINK menu activation and deactivation, safe live JIT invalidation/coherency for arbitrary already-compiled code, installing/restoring the **eleven native game RPC call-site hooks**, native PFWE callback registration while real game messages are in flight, unexpected disconnect during teardown, repeated activation without resetting PCSX2, simultaneous peers with actual game-controlled PFIM/PFIS/PFWE synchronization, race completion or multi-console limits.

This is a **successful disposable real-adapter lifecycle proof**, not a production installation or stock two-player gameplay result.
