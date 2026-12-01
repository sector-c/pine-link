#!/bin/sh
# Research-only IRX builder. Never modifies games/ISOs/emulator profiles.
set -eu
BASE=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
OUT=${1:?specify an empty disposable output directory}
if [ -e "$OUT" ]; then echo "Refusing non-new output directory: $OUT" >&2; exit 2; fi
mkdir -m 700 "$OUT"
ROOT=$(CDPATH= cd -- "$BASE/../../.." && pwd)
MIPS='--target=mipsel-none-elf -march=mips1 -mabi=32 -mno-abicalls -fno-pic -G0'
clang $MIPS -ffreestanding -fno-builtin -O0 -fno-stack-protector -c "$BASE/probe.c" -o "$OUT/probe.o"
clang $MIPS -c "$BASE/imports.S" -o "$OUT/imports.o"
clang $MIPS -ffreestanding -fno-builtin -O2 -c "$ROOT/research/gt3/iop_hostfs_peer.c" -o "$OUT/peer.o"
clang $MIPS -ffreestanding -fno-builtin -O2 -c "$ROOT/research/gt3/iop_hostfs_ioman.c" -o "$OUT/ioman.o"
clang $MIPS -ffreestanding -fno-builtin -O2 -c "$ROOT/research/gt3/iop_gt3_rpc_wire.c" -o "$OUT/rpc_wire.o"
clang $MIPS -ffreestanding -fno-builtin -O2 -c "$ROOT/research/gt3/iop_gt3_sif_proxy.c" -o "$OUT/sif_proxy.o"
clang $MIPS -ffreestanding -fno-builtin -O2 -c "$BASE/live_relay.c" -o "$OUT/live_relay.o"
ld.lld -m elf32ltsmip --emit-relocs -T "$BASE/link.ld" "$OUT/imports.o" "$OUT/probe.o" "$OUT/peer.o" "$OUT/ioman.o" "$OUT/rpc_wire.o" "$OUT/sif_proxy.o" "$OUT/live_relay.o" -o "$OUT/probe.elf"
python "$BASE/pack_irx_experiment.py" "$OUT/probe.elf" "$OUT/PDI1394.IRX" > "$OUT/pack.json"
printf 'research test-only PDI1394.IRX: %s\n' "$OUT/PDI1394.IRX"
