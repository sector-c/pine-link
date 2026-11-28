# GT3 experimental native adapter

Proof of concept for US Racing Pack PBPX-95503 / 8AA991B0 / 1.10 only. Read [live evidence](../../reports/gt3-us-110-poc.md) first. This directory is deliberately outside the active protocol registry. The normal PiNE.LINK command does not launch this engine.

Files: original assembly `guest/native_adapter.S`, linker script `guest/native.ld`, `native-patch-plan.json` (17 checked changes and original/core hashes), `gt3.u.110.protocol` (read-only original anchors), `mailbox_host.py` and `native_live.py`. Shared RPC state machine in `../../engines/ee_rpc_relay.py`.

Build the guest adapter with LLVM clang and lld (from repository root):

```sh
clang -target mipsel-none-elf -march=mips3 -mabi=32 -mno-abicalls -fno-pic -DMAILBOX_HI=0x004d -c research/gt3/guest/native_adapter.S -o /tmp/gt3-native.o
ld.lld -m elf32ltsmip -T research/gt3/guest/native.ld /tmp/gt3-native.o -o /tmp/native_adapter.elf
```

An equivalent **explicitly legacy** builder mode is available. It pins the
original fixed mailbox at 0x004D0000 and checks the known 880-byte code hash:

```sh
python research/gt3/build_guest.py --legacy-modified-core --base 0x004c0000 --size 0x8000 --output /tmp/native_adapter.elf
```

Do not pass only `--base 0x004c0000` to the dynamic builder: its mailbox
would be 0x004C1000 and the original patch plan expects 0x004D0000.
The legacy builder is **not a dynamic allocator or modified-ISO installer**.

The experimental unmodified-image research remains separate and disabled:

```sh
python research/gt3/build_guest.py --base 0x01801000 --size 0x8000 --output /tmp/gt3-dynamic.elf
python research/gt3/reloc_hooks.py /tmp/gt3-dynamic.elf
python -m research.gt3.live_hook_probe --seconds 60 /path/to/local/pcsx2.sock
```

The first two commands only produce offline guest bytes and proposed
game-specific hook words. The last command **reads only** verified original
instructions from a running US 1.10 stock guest. The optional
`--cooperative-stop` builder path is not a safe installer or remover.
See [the dynamic-install evidence and acceptance gates](DYNAMIC_INSTALL.md).
Neither native allocator ownership, EE instruction-cache synchronization nor
hot removal is qualified.

The tested ELF load segment at 0x004C0000 is 880 bytes (SHA-256 2959b1e56f1e78abf4b15dc76c3dd84d9e300b39491b14f5736041907f58a127). The experimental native run used the original bootstrap and a private modified CORE.GT3 container: verified original core SHA-256, changed the 17 words in the patch plan, included an additional load section at 0x004C0000 of 0x16000 bytes (original adapter text followed by zeroes), reserved the arena by shifting both heap starts, and rebuilt the container and its embedded consistency signature. The earlier local patch preparation was interactive and is not an automated installer in this commit. Do not overwrite original media or distribute modified game binaries. The committed sources and plan document the actual approach; an automated, verified installer remains a separate task.

For already prepared matching modified cores, boot stock PCSX2 Linux with separate profiles, enable PINE and use the actual distinct Unix sockets. From repository root:

```sh
python research/gt3/native_live.py --elf /tmp/native_adapter.elf --seconds 180 /path/a/pcsx2.sock /path/b/pcsx2.sock.28012
```

This standalone packaged launcher is adapted from the live test script; it has not itself undergone live qualification. It checks the guest identity, heap, worker magic, adapter bytes and patched words, and limits writes to the reserved mailbox. Do not run with Python -O; do not attach to unrelated games. Up to six local endpoints can be supplied, but only configurations in the live report are qualified. Start all consoles before entering i.LINK; choose Compete or Broadcast in the original menus. `--experimental-coalesce-keys` enables the four-console retry's pending duplicate key optimization, off by default. Stop all disposable VMs at the end of a bounded run; no hot restoration, disconnect recovery or save-state handling is promised. Do not expose PINE sockets remotely.

No proprietary game binaries, emulator or BIOS are included.
