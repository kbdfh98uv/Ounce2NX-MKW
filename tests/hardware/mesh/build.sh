#!/usr/bin/env bash
# Independent homebrew; no game data, no game profile, no runtime modification.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
cd "$ROOT"
: "${DEVKITPRO:=/opt/devkitpro}"
: "${UAM:=$ROOT/external/bin/o2n-uam}"
CC="$DEVKITPRO/devkitA64/bin/aarch64-none-elf-gcc"
TOOLS="$DEVKITPRO/tools/bin"
OUT="$ROOT/build/mesh-cert"
SD="$OUT/switch/mesh-cert"
test -x "$CC"
test -x "$UAM"
# Upstream Deko3D installs into LIBNX; older/custom installations may use portlibs.
DEKO_INCLUDE="${O2N_DEKO_INCLUDE:-}"
if [ -z "$DEKO_INCLUDE" ]; then
  for d in "$DEVKITPRO/libnx/include" "$DEVKITPRO/portlibs/switch/include"; do
    if [ -f "$d/deko3d.h" ]; then DEKO_INCLUDE="$d"; break; fi
  done
fi
if [ ! -f "$DEKO_INCLUDE/deko3d.h" ]; then echo "Deko3D header not found; set O2N_DEKO_INCLUDE" >&2; exit 1; fi
DEKO_LIB="${O2N_DEKO_LIB:-$(dirname "$DEKO_INCLUDE")/lib}"
test -f "$DEKO_LIB/libdeko3d.a"
mkdir -p "$SD"
rm -f "$SD/shaders.mesh.pack" "$SD/pixel.bin"
python3 tests/hardware/mesh/build_pack.py "$UAM" "$SD"
"$CC" -std=gnu11 -O2 -g -Wall -Wextra -Werror -ffunction-sections -fdata-sections \
  -march=armv8-a -mtune=cortex-a57 -mtp=soft -fPIE -D__SWITCH__ -D_GNU_SOURCE -D_FILE_OFFSET_BITS=64 \
  -Iinclude -isystem "$DEKO_INCLUDE" -isystem "$DEVKITPRO/libnx/include" -isystem "$DEVKITPRO/portlibs/switch/include" \
  -specs="$DEVKITPRO/libnx/switch.specs" -Wl,--gc-sections \
  tests/hardware/mesh/mesh_cert.c src/runtime/nvn_mesh_exec.c src/runtime/nvn_mesh_bind.c \
  src/runtime/nvn_mesh_arena.c src/runtime/nvn_mesh_session.c src/common/mesh_nvn.c \
  src/common/mesh_binding.c src/common/mesh_pack.c src/common/mesh_plan.c src/common/codec.c src/common/util.c \
  -L"$DEKO_LIB" -L"$DEVKITPRO/portlibs/switch/lib" -L"$DEVKITPRO/libnx/lib" -ldeko3d -lnx -lm -o "$OUT/mesh-cert.elf"
"$TOOLS/nacptool" --create "Mesh Certification" "Ounce2NX contributors" "0.1.0" "$OUT/mesh-cert.nacp"
"$TOOLS/elf2nro" "$OUT/mesh-cert.elf" "$SD/mesh-cert.nro" --nacp="$OUT/mesh-cert.nacp"
(cd "$SD" && sha256sum mesh-cert.nro shaders.mesh.pack pixel.bin > SHA256SUMS)
git rev-parse HEAD > "$SD/COMMIT"
echo "Copy $OUT/switch/mesh-cert to SD:/switch/mesh-cert"
