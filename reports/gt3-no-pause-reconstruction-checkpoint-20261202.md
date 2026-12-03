# GT3 automatic no-pause reconstruction checkpoint — 2026-12-02

This is the recovery specification for research PR #81. The automatic no-pause path previously demonstrated real PFIS traffic, but the final guest installer was not archived. The pause-gated production route remains unchanged. PR #82 integrated read-only lifecycle hardening, not the automatic installer.

## Recovered, independently checked in this pass

- The supplied main(17) source builds the historical aligned late-PFIM adapter: 1792 bytes, SHA-256 `fbec4403b9ca36e65d0d30b61a916134e5b03624da8dff0ba2d34caaa4b0373a`. This exactly matches the archived aligned adapter, not the subsequent installer payload.
- The existing 14-site manifest can be reduced to a proposed 13-site inventory by preserving the original early binding instruction, which has already executed before the menu boundary. The recovered host independently expects that original binding word to remain unchanged.
- [automatic_install_contract.py](../research/gt3/automatic_install_contract.py) derives that offline inventory. Eight new tests pass, and the original v6 staging trace passes its historical evidence audit.
- The 12 original AutoReservedHost regression tests pass with the recovered source, real derived adapter inventory, FakePine, and test-only in-memory substitutes for the lost installer and gate modules. Those substitutes are not actual guest code and must never be used for a live run.

## Exact surviving source provenance

Original archive: gt3-dual-no-pause-retry-pfim-evidence-20261202(1).zip. The following files survive and should be retained together, not solely in temporary execution directories.

| File | SHA-256 |
|---|---|
| run_dual_auto_qual_v5.py | 82d6f343e0e53470174b01ce75ebddf38779d3b04d9406b6b538a9a1f99b725b |
| run_dual_auto_qual_v6.py | 0a20f62c154d9249bb73a19d028cab8bee9d41ac5b03bab64609b888ea6a6c6d |
| research/gt3/auto_reserved_host.py | 542e3530da48427abfa563065d0686e2b58265568546fae9cb4f56e7ec6d859f |
| tests/test_gt3_auto_reserved_host.py | 57062e0bf4ca56fe07fa095c143dad61e2e7a7375d9250da663b35146143913d |
| dual-auto-live-v6/trace.jsonl | 311fc2371ceae233fc6da269cd9a27fc3a636228c9ee82f4663bc201e576af63 |

The v6 trace records both owned stock emulators staged, armed, gate verified, guest status 0, guest installer pointer 0x004B333C, 13 sites, and the same historical full payload SHA-256 `91ad28606d75a623a0a3769404a480e6ef0abf494334d4ce34499e8d47e7d90a`. The host attached with zero preinstalled peers. Later both guests reached status 2 and 354/354 control RPCs completed. No PFIS frames in v6. The later v8 PFIS milestone is separately documented in the existing race report (10,948 RPC completions, zero reported failures).

## Missing work, not evidence of failure

- `automatic_guest_hook_transaction.py`: actual guest executable installation transaction and cache-coherency behavior, not just the 13-site manifest.
- `permanent_core_gate_boot.py`: exact original permanent gate storage, fallback behavior, boot admission and emitted boot patch. The surviving host imports the gate location and gate words, but the exact values are not present in the staged trace.
- `experimental_permanent_gate_stage.py`: owned staging, readback, readiness publication and failure handling.
- `permanent-gate-test.pnach`: final generated patch; the older dormant-dispatch patch is not an interchangeable replacement.
- The final successful race runner revisions and their socket serialization changes must also be reconciled. v5/v6 are historical, hardcoded disposable research runners, not normal startup.

The old full payload digest is an evidence fingerprint, not a way to recover its bytes. A newly reconstructed guest must have its own digest and runtime evidence. Do not claim exact historical guest recovery based on matching the base adapter.

## Completion gates

1. Preserve original recovered scripts and evidence separately from active imports until the missing dependencies exist.
2. Reconstruct and audit the permanent gate and guest transaction against the actual original media and stock emulator behavior; prove fallback before readiness and absence of premature installer execution.
3. Independently verify stable state transitions, original inventory rejection, bounded installation, guest instruction-cache visibility and no writes from the host to original live instruction sites. Reject ambiguous ownership or identity and dispose only owned guests.
4. Reproduce the dual-console no-pause v6 host admission and then original two-console PFIS race traffic with fresh evidence. Verify actual competitors, results and same-cohort repeat races separately.
5. Integrate as an explicitly opt-in route first, with fail-closed configuration and startup/teardown regression tests. Never silently replace the already-working pause-gated route. Do not merge or enable the unfinished executable installer just because offline tests pass.

Direct GitHub clone was unavailable in this runtime (DNS failure); the supplied checkout and GitHub connector were used. No live emulator was launched in this reconstruction pass.

## Permanent source preservation completed in this pass

The four original source files are now preserved byte-for-byte as non-imported text snapshots in [reports/evidence/gt3-no-pause-recovery/](evidence/gt3-no-pause-recovery/). Git blob IDs matched the original ZIP contents:

| File | Git blob |
|---|---|
| auto_reserved_host.py.txt | 0179bbf6d23370b098188e0f53b4c6d8d7e08973 |
| test_gt3_auto_reserved_host.py.txt | 80685643c0398276f4ca5fe80da5843395c232df |
| run_dual_auto_qual_v5.py.txt | 52b5471211c143ebb140e91b6ed6c87fc2791e09 |
| run_dual_auto_qual_v6.py.txt | 99862a11d89954072817b847a6b93ba218ea675a |

The archive-only suffix is deliberate: importing the original host or runners before the three missing modules are reconstructed would fail. The independently tested offline contract and tests are active research files, with Git blobs `b12ad73145cde34d3152163c27078f9d25b5cc18` and `20ba74e934fca8994d433d2e234d00091fda61d1` matching the locally tested sources.

Run the offline checks with `python -m unittest discover -s tests -p test_gt3_automatic_install_contract.py -v`. The original v6 trace remains in the supplied evidence archive and the separate source-recovery ZIP. No exact permanent gate bytes, installer executable, or generated patch have been recovered in this pass.

## Permanent gate and guest transaction reference model

The next reconstruction pass added [automatic_gate_model.py](../research/gt3/automatic_gate_model.py) and [test_gt3_automatic_gate_model.py](../tests/test_gt3_automatic_gate_model.py). The model is deliberately offline and has no live memory backend, guest machine-code generator, or patch installer.

Observed historical ordering: both original v6 staging rows had status 0, staged and armed true, and guest writes not yet executed; host attachment then occurred with zero preinstalled peers. The recovered host recognizes status 0 (not installed), 1 (transaction in progress), and 2 (installed). The model preserves those three statuses. Its terminal failure representation is symbolic rather than an assertion about the lost executable's numeric error encoding.

Proposed behavior, not recovered machine instructions: permit stock fallback before arming only with intact original inventory and valid admission evidence; after such entry require a fresh guest for staging/arming. Require host attachment before beginning the one-shot transaction. Reject reentrant entry, boot epoch changes, invalid readback, interrupted transactions and loss of the installed inventory. Never publish readiness before the complete thirteen-site inventory and a separate visibility observation. The abstract host-attached latch is an ordering constraint; no historical guest address for it has been identified. Visibility is simulated, not proof of cache or recompiler behavior.

Validation: **12 new model tests plus 8 existing offline contract tests passed** in the supplied main(17) checkout with the previously recovered contract files. Interruption tests exercise all 14 possible progress boundaries (0 through 13). GitHub blob hashes match the locally tested files: model `daf27c69c7af340e0a5509d2a5561c3b8657efb3`; tests `5385dffac57ea52696cd9f3cf05fff3edc3b97bb`.

Reproduction: `python -m unittest tests.test_gt3_automatic_gate_model tests.test_gt3_automatic_install_contract -v`.

**Still missing:** independently validated permanent gate placement and lifetime in the actual CORE, executable guest installation and visibility proof, the staging implementation, and the generated patch. No live emulator was run and no production route was changed. Do not substitute the reference model for any of the historical missing import modules.
