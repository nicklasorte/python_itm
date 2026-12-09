#!/usr/bin/env bash
# Build the NTIA/ITS C++ ITM as a shared library for the test oracle.
#
# Usage: tests/oracle/build.sh [NTIA_DIR] [OUT_DIR]
#   NTIA_DIR  a clone of https://github.com/NTIA/itm (default: ../ntia_itm
#             next to this repository), checked out at the pinned commit
#   OUT_DIR   where to put the library (default: tests/oracle/build)
#
# Applies the two fixes from matlab_itm check_cpp_reference.sh (Windows
# include paths and the DLL export) and compiles with -ffp-contract=off, so
# no multiply-adds are fused (PLAN.md, RT-08). Exact agreement with the
# stored references is expected on x86-64 Linux only.
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../.." && pwd)
NTIA=$(cd "${1:-$REPO/../ntia_itm}" && pwd)
OUT=${2:-$HERE/build}
CXX=${CXX:-g++}

rm -rf "$OUT/src" "$OUT/include"
mkdir -p "$OUT"
cp -r "$NTIA/src" "$NTIA/include" "$OUT/"

# Portable in-place edit (GNU and BSD sed differ on -i).
fix() { sed "$1" "$2" > "$2.tmp" && mv "$2.tmp" "$2"; }
for f in "$OUT"/src/*.cpp; do fix 's#\.\.\\include\\#../include/#g' "$f"; done
fix 's/#define DLLEXPORT extern "C" __declspec(dllexport)/#define DLLEXPORT extern "C"/' "$OUT/include/itm.h"
grep -q '__declspec' "$OUT/include/itm.h" && { echo "DLLEXPORT fix did not apply" >&2; exit 1; }

case "$(uname -s)" in
    Darwin) LIB=libitm.dylib ;;
    MINGW*|MSYS*|CYGWIN*) LIB=itm.dll ;;
    *) LIB=libitm.so ;;
esac

"$CXX" -O2 -ffp-contract=off -fPIC -shared -o "$OUT/$LIB" "$OUT"/src/*.cpp -I"$OUT/include"
echo "$OUT/$LIB"
echo "NTIA commit: $(git -C "$NTIA" rev-parse --short HEAD 2>/dev/null || echo unknown)"
