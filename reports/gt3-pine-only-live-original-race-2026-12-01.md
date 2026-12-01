# PINE-only original GT3: two stock PCSX2 consoles enter multiplayer race

**Date:** December 1, 2026. **Status:** live two-console PFIM/PFWE and
original-size PFIS race-frame exchange verified using **PINE/EE resident code
alone**; completed race/results and production lifecycle remain unqualified.

## Environment

- Two independently booted stock PCSX2 **2.9.129** instances on Linux, with
  private configurations and separate X displays and PINE Unix sockets.
- Both boot the same **unchanged original GT3 USA 1.10 ISO**, original
  executable identity `PBPX-95503`, CRC `8AA991B0`.
- Both profiles explicitly configure `HostFs = false`,
  `EnablePatches = false`, `EnablePINE = true`; there is **no DA09
  replacement PDI1394.IRX** or data-only module redirect. PCSX2's
  own GameDB compatibility patches may still appear in its log; those are
  not DA09 installation and do not modify the ISO.
- The host is the existing `research.gt3.managed_install`
  and `FullResidentHost` with `worker_entry='late-pfim'`. This experiment
  uses the **existing opt-in session-key coalescing/refresh hypothesis**
  (`coalesce_observed_key=True, key_refresh_seconds=1.0`), which is
  deliberately not an approved production policy. No external HostFS relay.
- This test used the local source checkpoint in
  `/mnt/data/work/gt3-pine-next` with the same existing 14-hook EE
  resident adapter and host callback safety changes as PR #76. Local
  `mailbox_host.py` is not byte-for-byte identical to the branch version;
  branch tests/CI must qualify the exact merge content separately.

## Original runtime sequence and evidence

1. Both PCSX2 processes booted the unchanged retail image and were
   independently paused via ordinary emulator hotkeys **before** entering
   i.LINK. PINE read the exact game identity, 14 original pre-install
   words, initialized native driver state, and consistent allocator lists.
2. The original native heap allocator preflight found a suitable
   aligned **32 KiB** arena on both original guests. The existing
   PINE-only staged installation committed the **14 EE hooks** and native
   MIPS resident code, verified writes/readback, and attached the host
   while both were still paused. No IRX or on-disk game patch.
3. Both VMs resumed using ordinary emulator inputs. GT3 entered
   Arcade > i.LINK Battle; the host handled native PFIM completions
   and observed real EE PFWE callback consumption. Both original
   games displayed separate **Console ID 1 / 2**.
4. Both selected **Compete**. Console ID 1 proceeded to
   **Super Speedway** course selection while the other original game
   displayed Waiting..., as expected for the peer without menu control.
   The selection continued through Class C, Altezza RS200,
   Automatic transmission and Racing mode.
5. Both original guests entered the Super Speedway load/race path;
   Console B drew the authentic two-lap race HUD while Console A displayed
   the original track camera. An independent A race HUD or visible
   synchronized opponent was not confirmed. A real
   PINE-only host checkpoint recorded **223 / 221 PFIS requests**,
   then **1,153 / 1,151**, then **3,016 / 3,015** and rising.
   Every checkpoint had zero PFIS failure replies and an active native
   EE host. The original PFIS requests are 124 bytes, with
   full 992-byte original result replies.
6. Normal controller Cross acceleration during the live race moved the
   original B speedometer to **13 mph**, while PFIS exchange continued.
   Full lap completion and both results screens were **not** validated.

At the 3,016/3,015 checkpoint, both `pfis_frames_submitted` and
`pfis_completions_published` matched their per-console PFIS request
counts; there were zero reported future-frame or cancelled replies
and zero PFWE pending entries. Both guest EE worker heartbeats
continued to advance.

## What this proves and does not prove

This is **real original GT3 game execution on stock PCSX2**, not a
synthetic test and not the DA09 replacement driver. It establishes
PINE-only native EE installation, two-console topology, accepted
original-game PFIM/PFWE, successful Compete/Waiting progression,
original B race HUD, original A track camera and sustained two-way PFIS.

It does **not** prove safe generic hot-detach, native worker deletion,
VM reset or save-state handling, a full race/results lifecycle, a
Windows release, or automatic admission in ordinary PiNE.LINK.
The test still uses explicitly managed/paused disposable emulator
processes, and the 32 KiB guest code remains resident for their
lifetimes. The original game executable instructions are patched
**at runtime** through PINE, though the ISO remains untouched.

The existing supervised cleanup remains dispose-only. New
`FullResidentHost.poll()` source changes in PR #76 explicitly
`retire()` unsent host work on a fault, and have focused
offline tests, but were **not part of the running live process**.

No copyrighted BIOS, ISO, proprietary IRX, memory dumps or
emulator binaries are committed with this report.
