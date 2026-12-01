#!/bin/sh
set -eu
SRC=${1:?usage: build_with_prepared_yacardemu.sh /absolute/prepared/YACardEmu-source}
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
g++ -std=c++17 -O2 -pthread -I"$SRC" -I"$SRC/include" \
    "$ROOT/reader_socket_cobra_lifecycle.cpp" "$SRC/CardIo.cpp" "$SRC/C1231LR.cpp" \
    -o "$ROOT/reader_socket_cobra_lifecycle"
echo "built $ROOT/reader_socket_cobra_lifecycle"
