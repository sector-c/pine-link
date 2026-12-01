# GT3 DA02: Native guest-owned adapter and bootstrap restoration on stock PCSX2

Date: November 30, 2026. **Two controlled disposable-VM successes. Experimental research, not unattended non-owned installation.**

## Successful native allocator-backed installation

Using independently launched, unmodified Linux PCSX2 2.9.129 and original GT3 USA v1.10, a stock F9 native patch temporarily installed the authenticated 1 KiB allocator trampoline at 0x0049ED40 after original-game initialization. The malloc hook at 0x0026C3AC was redirected by a separate original-state-guarded native patch. GT3 executed its own memalign(64, 32768), returned a 64-byte-aligned 32 KiB **game-owned allocation at 0x00AC4140** and displayed genuine allocated Rep flags (0xFFFFFFFF/0xFFFFFFFF). The native F9 mechanism then restored the original malloc hook (0xFFB00000).

The first full adapter attempt failed its own preflight because original game primitives were checked while running rather than paused, and did not install. The second attempt correctly paused, verified native primitive signatures and built the existing 2,736-byte STATUS-ACK PFWE guest at the game-owned allocation. That attempt discovered a legitimate condition: GT3 memalign is **not** calloc and returned memory was not zero. It stopped before hook activation.

In the successful third experiment, PCSX2's existing EXTENDED 4-code CPU-thread VSync bulk-fill primitive zero-initialized only those 32 KiB: 8192 guest-owned 32-bit words, original allocated Rep and PFWE guards checked. An exact readback confirmed all 32 KiB zero. The patch was then disabled. Five chained stock VSync patch groups staged all 2,736 adapter code bytes, progress marker 5/5; the guarded 14-hook activation applied all original integration hooks and was disabled. **No PINE guest writes occurred during native allocation, zero-init, code staging or hook activation. No external GT3 native allocator free-list edits were made.**

The original GT3 Arcade i.LINK Battle menu registered relocated PFWE handler 0x00AC4490, guest handoff=1, readiness=1, thread 27 and generation 3611014849. Only after the guest was running did the existing research host use PINE writes for the normal callback mailbox. A STATUS callback returned ACK ID 1, matching generation, fault 0, and exact original-game 76-byte native status. A fresh PINE observer connected after the old observer disconnected and saw the same handler/generation, heartbeat 114. PCSX2 remained alive; the owned scratch test VM, hub and Xvfb later exited 0/0/0.

## Temporary borrowed bootstrap cleanup

The first restoration harness incorrectly demanded that the borrowed 1 KiB image remain bit-for-bit unchanged *after executing*. In fact, the allocator bootstrap itself deliberately modified only these three state words:

- 0x0049F000: 0 -> 2 (phase)
- 0x0049F004: 0 -> 0x00AC4140 (returned native pointer)
- 0x0049F00C: 0 -> 2 (call counter)

The corrected second experiment checked the **entire 1,024 bytes**, allowed precisely those three self-updates and observed no other changes. After restoring the malloc hook via native stock F9, a separate D-guarded stock EXTENDED 4-code patch cleared all **256 words** in the temporary bootstrap region and was deactivated. Exact readback confirmed the **entire borrowed cave returned to its original zero bytes**, and the allocated Rep flags remained valid. The game-owned adapter was then initialized, staged and activated through stock F9 as above, with **no PINE installation writes**.

The second original GT3 i.LINK Battle run succeeded: PFWE target 0x00AC4490, handoff and readiness 1, thread 21, generation 1377576740, STATUS ACK ID1 with exact 76-byte native game effects, fresh independent PINE reconnect heartbeat 114 while PCSX2 remained alive. All three owned disposable processes exited 0/0/0. The original temporary malloc hook and all temporary borrowed bootstrap bytes were restored **before** native PFWE activation.

## Remaining limitations

The relocated **32 KiB resident allocation is genuinely game-owned**, avoiding the prior 11 host-forged native allocator edits. The temporary 1 KiB executable bootstrap is still borrowed during execution; full post-call restoration does not prove exclusive ownership/quiescence while active. There is no authenticated VM reset/savestate epoch, full EE/IOP inter-thread lock, general atomic rollback/hot-free, assured recovery after mid-session disconnect or actual two-independent-console native multiplayer.

The source and protocol implementation of the previously verified PFWE callback, STATUS acknowledgement and replay rejection were not changed. Keep **PR #38 draft**. Do not auto-install on arbitrary non-owned PCSX2 user sessions based solely on these disposable experiments.

## Exact evidence

- First successful guest-owned native adapter archive: gt3_da02_stock_guest_owned_native_adapter_20261130.zip; SHA256 **50eb96b236164ca0bfda55dbfad5418bd61cb12f6fbb57b6f8cb98da4e256cb5**. Successful harness SHA256 880608ba9c8ed14e27695cddbdf816621c98b7f366ec9102376abf82893c7263; stdout 4037b51b17895299218bada32427c8995215cec30d6ca5d1cf7dd1130d597fd2; native emulator log c5bbb2f7f66ae6568325ff2576e43efcca7e1ffcd91353b4814975f9bb3f3df1.
- Restored bootstrap and full second native success: gt3_da02_guest_owned_bootstrap_restoration_20261130.zip; SHA256 **524312373d01d7b834e665df679981b7e49610184cb79e9b4a11a40f343c9ee8**. Successful script SHA256 5dea1db45eefabab6154e63ed5467c37b4f0c1f20f34b5af14e4a333e73e28e9; stdout acd1a93c5f08d3b897555db98db3f4293b9c146d0fe09545a527cfc1351eaf87; stock emulator log de3fc5924d1ed5b42acd8ee432c33e101c05ecb48e15d0282dce26b4bc5bf1c3.

Both archives contain scripts and logs only, **no game ISO, BIOS or emulator executable**.


## Additional live original guest reset after native PFWE activity

A separate third stock PCSX2 2.9.129 scratch-profile VM repeated the
**full guest-native allocation** and cleaned-bootstrap F9 path:
memalign(64,32768) at 0x00AC4140, native Rep flags allocated,
1KiB temporary hook/borrowed code restored to originals, full 32KiB
allocated region zeroed through native F9, 2,736-byte unchanged native
adapter image staged via chained VSync, all 14 original GT3 hooks
conditionally activated. **No PINE guest installation writes**.
Original GT3 i.LINK Battle completed native handoff to PFWE target
0x00AC4490, ready=1, thread 21, generation **969396712**.
A PFWE STATUS callback returned ACK ID1 and exact original 76-byte
GT3 status effect. A fresh PINE observer rediscovered the same active
worker at heartbeat 114.

While the original PCSX2 process remained alive, the harness issued
the normal **F8 VM reset**. Strict read-only observations then
confirmed both guest code and generation were erased, stage/activation
markers returned to zero, the original malloc hook and PFWE handler
returned, the full original native prelink tuple reinitialized, and
the entire 1KiB temporary bootstrap region remained its original
zero bytes. **PCSX2 PID 30686 and Unix PINE socket inode 1325609 did
not change.** A *new* independently opened PINE client recognized
the reset GT3 executable and original PFWE handler; closing it did
not stop PCSX2. Only after that final observation did the disposable
test owner shut down VM, hub and Xvfb (exit **0/0/0**).

This extends the earlier reset tests from externally synthesized
heap metadata to the **new genuinely game-owned adapter**. It
demonstrates controlled game reset without emulator process restart,
**not** automatic host reconciliation, authenticated savestate epoch,
restoration of active gameplay, guest native hot-free, or seamless
multiplayer rejoin. PR #38 remains draft.

The exact test script and logs are in
`gt3_da02_game_owned_native_reset_recovery_20261130.zip` SHA256
`95a673f7190b91052f8d3891ec30d82bfab4c8db1b5b178ba1bfa9f16aaf4a69`.
Script SHA256 `782bbb8ab245e7d4feb480cc7eb4047dea1eb8c582800fc1de083bf84c8074db`;
stdout SHA256 `9ea293e80ff4d3213b242fc6e88e54e77f5a2202ce28fb08871e93b3f1547650`;
stock PCSX2 log SHA256 `296e17dfd5891f5542072eb56e12e7a4eab948f5c5c1730fb23177ed0e5a7077`.
