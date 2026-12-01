# GT3 DA02: PINE-only native allocator, guest hook commit and safe pre-commit abort

**Date:** 2026-11-30. Stock **unmodified PCSX2 2.9.129 Linux**, original GT3 USA v1.10, independently launched **owned/disposable** research instances. **No .pnach, no Cabinet Manager, no production auto-installer.**

## Positive live trial

Original GT3 1.10 was discovered in its pre-link state. While the disposable VM reported paused through stock PINE, the host staged a bounded **1,024-byte research bootstrap** into a verified empty original GT3 code cave at **0x0049ED40** and changed **one** original malloc word at **0x0026C3AC** through PINE. No stock PCSX2 patch file was created and F9 was never used. The bootstrap cave and first hot-word PINE write lack a continuous execution/reset/JIT lease and are **not safe for unattended user-owned VMs**.

After normal resume, GT3 invoked its original malloc. The guest bootstrap called native **memalign(64,32768)** and received a GT3 allocator-owned block at **0x00AC4140**, with the expected two **0xFFFFFFFF** native Rep ownership markers. This avoided all eleven external native heap edits. During a bounded wait in the intercepted original EE malloc thread, PINE initialized only that allocated block and transferred a **3,472-byte** resident image. It contained the original already-verified **2,736-byte PFWE STATUS-ACK adapter prefix, byte-for-byte unchanged**, plus a 736-byte guest commit routine and its exact fourteen audited hook triples. Full code/data readback passed while all **14 original GT3 SIF hook words remained unchanged**.

PINE sent only a *data command* to trigger guest execution. The guest commit validated original PFWE server state, native Rep markers, absence of pending SIF queue/packet activity, a 32-bit FNV1a checksum across the unchanged 2,736-byte adapter prefix, and all fourteen original hook instructions. From the native **EE DIntr/EIntr** critical section, it revalidated hook/queue values then **wrote all 14 hooks itself**, issued EE FlushCache, and acknowledged the commit. The bootstrap **restored the one temporary malloc instruction itself** before leaving the original game call frame. There were **zero .pnach files, zero F9 operations and zero PINE writes to the 14 integration hook sites**.

Normal GT3 **Arcade > i.LINK Battle** executed the resident: registered PFWE handler **0x00AC49D0**, handoff=1, ready=1, native worker thread=21, heartbeat=46, generation **2151050042**. One native STATUS callback returned **ACK ID 1**, the correct generation, fault 0, idle mailbox, and exactly matched GT3's original **76-byte** status block. The PINE client closed while PCSX2 remained running. Separately owned disposable emulator/hub/Xvfb exited **0/0/0** and the bounded harness created its success marker.

## PINE-only corrupt-image abort and native free

A **separate fresh stock PCSX2 VM** repeated the same no-.pnach bootstrap. Guest memalign again returned **0x00AC4140**, and PINE transferred the 3,472-byte guest image with all 14 hooks unchanged. A deliberately corrupted word at resident image offset **+0x40** made the guest's pre-commit integrity check reject activation. Results:

- All fourteen GT3 integration hook words remained original; the guest wrote **zero** of them.
- Guest-native free returned the allocated block; original Rep markers became **0x00000000/0x00000000**.
- The guest restored the original single malloc instruction at **0x0026C3AC**, with no patch file.
- PINE disconnected and PCSX2 remained running; emulator/hub/Xvfb owned cleanup **0/0/0**, cgroup OOM=0, OOM-kill=0. Success marker present.

A previous positive and corrupted-payload trial used F9 for the *one-word bootstrap only*; both also passed and are retained as corroboration. The latest positive **and** negative experiments used **PINE only**.

## Source and reproducibility

New **research-only** code in this PR:

- `research/gt3/guest/native_alloc_pineonly.S`: bounded GT3 memalign bootstrap, PINE data command, guest self-restore and abort/free.
- `research/gt3/guest/guest_commit.inc.S`: code/native-PFWE validation, DIntr/EIntr guarded 14-hook guest commit and cache syscall.
- `research/gt3/guest_commit_candidate.py`: offline builder, audited hook table and FNV, validates exact original PFWE prefix and entry offset, no guest writes.
- `tests/test_gt3_guest_commit_candidate.py`: **nine new focused tests passed**, including byte-exact original PFWE prefix, audit table, two native arena relocations and exact 1KiB bootstrap ELF.

All four newly committed Git blobs match the locally tested source-file SHA-1 object IDs; default managed/automatic hub code and verified PFWE/ACK/replay behavior were **not changed**. Existing full post-integration regression was already satisfied and intentionally not rerun.

Reproducible research archive **`gt3_da02_pine_guest_owned_commit_evidence_20261130.zip`**, SHA-256 **`8354e73006bc31cb86fe65d595cf9fb7f9a56497b4d5c72d6595b26e2e76973d`**; includes exact positive/negative and prior one-word-F9 prototype harness source, new builder/assembly/tests, live stdout, stock PCSX2 logs, manifest hashes. **No game ISO, BIOS or emulator binary.** The bounded research scripts contain machine-specific paths and are *not production launchers*.

## Qualification decision

**Demonstrated in controlled owned/disposable stock PCs:** removing all 25 F9 activation edits by having GT3 allocate memory natively and execute a verified fourteen-hook commit; PINE transports payload, command, and STATUS mailbox traffic; valid PFWE/ACK/status effects and corruption rejection before any hook edits; guest frees allocation on pre-commit failure; no Cabinet Manager or .pnach requirement in these trials.

**NOT QUALIFIED for automatic independent writable attachment:** original game bootstrap uses a **non-owned 1KiB code cave** and a **PINE hot-written single original instruction with no continuous exclusive CPU/IOP/JIT/reset lease**. Neither GT3 DIntr nor host PINE protects against VM reset, IOP concurrency or partial commit interruption. It is not proven safe to roll back after *some* of fourteen hook writes, free an active native worker, reconcile in-flight PFIM/PFIS/PFWE, detect an indistinguishable save-state epoch, or attach arbitrary existing user-owned VMs. No two-real-emulator native multiplayer test yet. FNV1a is only accidental-corruption protection, not authentication.

**Next actual engineering target:** replace that **one remaining unsafe initial bootstrap activation** with a supported stock PCSX2/GT3 safe-point contract (game boot registered guest callback, guest-owned loader hook, or optional host execution lease if available) and qualify reset-during-commit and non-destructive rollback. Keep PR #38 **draft**. Do not enable automatic PINE writes into arbitrary running emulators.
