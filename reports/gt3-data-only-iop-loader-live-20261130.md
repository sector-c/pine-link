# GT3 DA04: verified data-only IOP module loading on stock PCSX2

**Qualification:** original external IOP module loaded on stock PCSX2 2.9.129 Linux using the game's own unchanged module loader; native GT3 multiplayer replacement not implemented by this experiment.

## Discovery and real causal test (2026-11-30/12-01)

The user-supplied original GT3 USA v1.10 ISO contains CORE.GT3 SHA-256 `fdcea2aa43231873592adee0fb96499f2e40979e0269191af1eafcf95da12b0b`, which decompresses to the verified original EE image SHA-256 `e7a00af1e924711e2441c9c0c00ad3a1f4b3f8b251cafac644a94d059abf3645`. Original PDI1394.IRX SHA-256: `72036438c02856ee2d3a6d01fbc4149b9be2fc3a52abb435717792193c421f3f`.

The original IOP loader is data-driven, as documented independently by the [GT3 decomp's T009](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/src/game/app/T009_race_iop_load_modules.cpp) and [T524](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/src/engine/pdi/T524_iop_load_module_base.cpp). The retail original EE image matches their command/pointer layout: `g_00308B00` script, `g_00308D48` PDI script, `0x00308D84` original pdi1394.irx load command. The loader builds `prefix + uppercase(module) + suffix` and uses native `sceSifLoadModule`, not a shell execution or arbitrary IOP memory write.

Using a **private PCSX2 profile** and its **existing boot-time Patches mechanism**, we altered exactly these three EE **DATA POINTERS** (not MIPS instructions):

| Pointer address | Original value | Replacement | Purpose |
|---|---|---|---|
| `0x00308B2C` | `0x00308E08` | `0x00308DC8` | Keep reboot/system modules on original disc script |
| `0x00308E10` | `0x00308DB8` | `0x00352F80` | PDI script prefix to already-existing `host:` string |
| `0x00308E28` | `0x00350B40` | `0x00308DC0` | PDI script suffix to original empty string, not `;1` |

**Wrong candidate recorded and rejected:** `0x00343BB8` is `host:data/`, **not `host:`**. That first experimental prefix loaded i.LINK from disc but left the game waiting for PDI modules. The corrected pointer to original `host:` at `0x00352F80` allowed all six original PDI modules to load from private HostFS.

In the original **live disposable proof**, the ISO was hardlinked into the private `media/GT3.iso` folder. This was acceptable only as a disposable experiment and was subsequently rejected for reusable production staging because HostFS may write to an alias of the same inode. The **new staging utility makes an independent inode** through a filesystem copy-on-write clone where supported or a complete copy, then marks that private ISO read-only. The **six unchanged original PDI modules were extracted from the user's original ISO into that media directory**. Stock PCSX2 was configured in the disposable profile with `HostFs=true` and patches enabled. PCSX2's `VMManager` sets HostFS root to the ISO parent directory, and `IopBios` permits the local `host:` path when the emulator's HostFS opt-in is enabled.

**Decisive external-module proof:** In a second disposable run, only the IOP export library version word in a **private copy** of `PDI1394.IRX` was changed from `0x00000101` (1.01) to `0x00000102` (1.02), retaining the original binary elsewhere. Stock PCSX2 logged:

```text
[7.5250] RegisterLibraryEntries:  pdi1394 version 1.02
```

The unmodified original module loaded with the same three pointer edits logged:

```text
[7.5139] RegisterLibraryEntries:  pdi1394 version 1.01
```

The real live PINE read-only snapshots at roughly 2 s and 5 s confirmed `(0x00308B2C, 0x00308E10, 0x00308E28) = (0x00308DC8, 0x00352F80, 0x00308DC0)` while the original game was running. The scratch process ended normally after 20 seconds; user ISO/BIOS and normal PCSX2 configuration were not modified. A third scratch run also confirmed native SIF client registration using **read-only PINE** at about eight seconds: magic0=0xAC1DCAFE, magic1=0xDEADBEAF, original PFWE service=0x45574650, registered handler=0x0026E5C0, nonzero PFIM control and PFIS frame bindings. The external modified-version IRX still loaded as 1.02. No 14 EE executable hook writes, runtime PINE memory writes, debugger-stopped EE execution, or modified PCSX2 build were needed in the **successful IOP module load trial**.

## Reproducible offline staging (original copyrighted inputs supplied by each user)

`research/gt3/data_only_iop_loader.py` first verifies the original CORE.GT3 compressed and uncompressed SHA-256, original loader word values and literal strings, original PDI1394.IRX SHA-256 and version, and ISO9660 required members, then generates only:

- an **independent private ISO copy**: copy-on-write reflink where supported, full copy otherwise (up to 3.7 GB); no writable hardlinks to the user's original image,
- the six **extracted original PDI** modules in a private HostFS root,
- a three-line **data-only, game-specific** `.pnach` for the caller's **disposable PCSX2** patch directory,
- a JSON manifest declaring **no multiplayer replacement**.

It does not alter the ISO, write guest memory, enable HostFS globally, modify any user profile, launch/terminate PCSX2, install a replacement IRX or enable PiNE.LINK GT3 multiplayer. The private ISO copy may require an extra 3.7 GB when the filesystem does not support CoW cloning; this is an explicit safety cost rather than risking a writable hardlink to the user's image.

Example offline command for a verified, owned disposable test:

```sh
python -m research.gt3.data_only_iop_loader --iso /path/to/original-gt3-usa-v1.10.iso --output /path/to/new-disposable-stage --confirm-disposable
```

**This is currently a research mechanism, not an end-user setup requirement.** In eventual integration PiNE.LINK must manage its own per-game staging and avoid asking users to fetch/prepare IOP modules or manually maintain patch files. HostFS is a separate emulator opt-in and must be confined to a private directory; normal game/other profiles must never be modified implicitly.

## Next actual multiplayer implementation target

A new, independently authored **IOP-compatible PDI1394.IRX** must provide the original GT3 SIF RPC contracts **PFIM**, **PFIS** and outbound **PFWE** and expose a bounded host-mediated EE-visible mailbox/ring so PiNE.LINK's PINE client can transfer peer traffic. The original EE driver can then invoke its **unchanged** `sceSifCallRpc`, queue/status and link-frame routines, avoiding the previous 14 EE code hooks. The existing compiled EE adapter cannot simply be used as an IOP IRX: it runs on the EE architecture/ABI and would need to be replaced by a new IOP service. The original IOP module's actual runtime imports/ABI and IOP↔EE DMA/access patterns still need reverse engineering and live validation.

Stock PINE maps IOP RAM through a handler at `0x1C000000` and the PINE memory primitives use `vtlb_ramRead/Write`, which reject handler addresses. Thus **PINE direct access to IOP RAM is not a supported shortcut**; the replacement IOP module must explicitly communicate through accessible EE memory via the game's SIF infrastructure.

**Do not claim complete production GT3 multiplayer, automatic reattachment to already-running GT3, or code-free setup.** This mechanism is a *pre-boot*, data-pointer-controlled original-game module load, not a proven hot-attach. Unlike the old PINE 14-hook method, no live EE executable patch is needed for module loading. A real replacement IOP module remains to be implemented and verified before automatic activation.

Source links:
- [GT3 module script T009](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/src/game/app/T009_race_iop_load_modules.cpp)
- [GT3 module loader T524](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/src/engine/pdi/T524_iop_load_module_base.cpp)
- [PCSX2 HostFS root source](https://github.com/PCSX2/pcsx2/blob/master/pcsx2/VMManager.cpp)
- [PCSX2 HostFS handling](https://github.com/PCSX2/pcsx2/blob/master/pcsx2/IopBios.cpp)
- [PCSX2 original PINE interface](https://github.com/PCSX2/pcsx2/blob/master/pcsx2/PINE.cpp)
