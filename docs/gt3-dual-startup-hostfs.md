# GT3 dual-startup HostFS bridge (research qualification)

This change separates **boot-time adapter preparation** from **joining a multiplayer session**. It supports both intended startup orders in the host-side design, but no compatible replacement `PDI1394.IRX` has shipped yet. The stock IRX is not a multiplayer adapter and will never be called "connected" by this code. No production guest-memory writes are enabled.

## Experimental first-time preparation, independently running PCSX2

The ordinary PiNE.LINK hub has explicit research flags, not a separate dependency tree:

```sh
python pine_link.py --gt3-game-workspace ./game-data \
  --gt3-prepare-iso "/path/to/Gran Turismo 3 USA v1.10.iso" \
  --gt3-prepare-slot 1 --gt3-prepare-experimental \
  --gt3-profile-source "/path/to/PCSX2" --slot 7651
```

This independently verifies the original USA v1.10 disc, creates `game-data/games/GT3-USA-v1.10/A1/`, stages original PDI modules under `media/`, creates fixed-size `PINEGT3.TX` and `PINEGT3.RX` guest/host mailboxes, and copies the selected PCSX2 profile into `config/PCSX2`. The private config enables HostFS, game-specific data-only patches, and PINE on port 7651. Per-slot cards are separate under `config/PCSX2/memcards`. The original ISO and regular PCSX2 profile are untouched. The private ISO uses a **separate inode**, preferring CoW clone, with a full copy otherwise; allow disk space accordingly.

PiNE.LINK **does not launch or terminate PCSX2**. To use the private boot configuration, start PCSX2 using its `-datapath` option pointing to the generated `A1/config` directory and select `A1/media/GT3.iso` for boot. Each independently running emulator needs its own slot/profile and `media/` HostFS root. Other slots can be prepared separately, e.g. `--gt3-prepare-slot 2` with `--slot 7651` and an appropriate source profile.

**Live verification:** on stock PCSX2 Linux 2.9.129 with the supplied original ISO, the automatically staged A1 profile booted the original loader and logged `HLE Host: Set 'host:' root path .../A1/media` and `RegisterLibraryEntries: pdi1394 version 1.01` at about eight seconds. The adapter was the *original*, not a replacement.

## Start PiNE.LINK after GT3 booted

```sh
python pine_link.py --gt3-startup-observe --gt3-game-workspace ./game-data --slot 7651
```

`Gt3StartupSupervisor` observes the independently running GT3 identity through the existing hub and monitors the prepared slot. If no adapter was loaded, it reports `adapter-not-ready` or `restart-required`, not a false success. If a **future vetted module** writes a fresh READY record to HostFS before PiNE.LINK starts, `HostBridge` can issue a random host-generation HELLO challenge and accept only the matching HELLO_ACK. Repeating with a restarted PiNE.LINK process generates a new host nonce while keeping the running guest and original ISO untouched.

The `HostFs` wire format has two slots of 1104 bytes per file, using little-endian stamped headers, generation IDs, monotonically increasing sequences and CRC32 plus duplicate tail stamps. Corrupted/partially written records fail closed. A guest must respond to a fresh nonce challenge; stale READY files do not count as a connection. CRC32 is accidental-corruption protection, **not an authentication or hostile-process boundary**.

The current `HostBridge` is host-only and intentionally cannot supply a guest adapter by itself. The `SimulatedIop` class is a test stub used to exercise both startup orders, host restart, guest reset, stale records and isolation. It must not be mistaken for a stock-PCXS2 live result.

## Remaining production work

1. Create, build and package a **new compatible IOP `PDI1394.IRX`** which preserves original PFIM/PFIS/PFWE contracts and implements HostFS READY/HELLO_ACK/heartbeat and bounded frame exchange. The tested original IRX cannot connect to PiNE.LINK.
2. Qualify HostFS file I/O from **actual IOP code**, service scheduling, frame latency, 60 Hz file traffic and reply semantics, plus disconnected behavior and mid-race connection loss.
3. Replace the original-only research staging mode with a vendored reviewed IOP binary, fixed digest/version/ABI checks, automated per-game private profiles and full lifecycle policy. Do not allow arbitrary user-supplied replacement IRXs or default `HostFs=true` in unrelated PCSX2 profiles.
4. Demonstrate two actual original GT3 sessions racing from countdown through results. The older 5m31s transport test did not finish two laps.

**Current status:** Pre-boot original-module loading is proven with automated staging. Both host-side startup orders are implemented/tested synthetically. Real late-connect GT3 remains blocked by the missing compatible IOP module, not by emulator hot-EE instruction writes.
