#!/usr/bin/env bash
# Standalone homebrew certifying the isolated MKW 1.8.0 real-shader subset on
# a stock Switch V1. The two packs are private inputs copied from
# O2N_REAL_PACK_DIR; nothing proprietary is committed or embedded here.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
cd "$ROOT"
export DEVKITPRO="${DEVKITPRO:-/opt/devkitpro}"
export DEVKITA64="${DEVKITA64:-$DEVKITPRO/devkitA64}"
CC="$DEVKITPRO/devkitA64/bin/aarch64-none-elf-gcc"
TOOLS="$DEVKITPRO/tools/bin"
OUT="$ROOT/build/mesh-real-cert"
SD="$OUT/switch/mesh-real-cert"
test -x "$CC"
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
rm -f "$SD/mesh-real-cert.nro" "$SD/shaders.mesh.pack" "$SD/shaders.pack"
"$CC" -std=gnu11 -O2 -g -Wall -Wextra -Werror -ffunction-sections -fdata-sections \
  -march=armv8-a -mtune=cortex-a57 -mtp=soft -fPIE -D__SWITCH__ -D_GNU_SOURCE -D_FILE_OFFSET_BITS=64 \
  -Iinclude -isystem "$DEKO_INCLUDE" -isystem "$DEVKITPRO/libnx/include" -isystem "$DEVKITPRO/portlibs/switch/include" \
  -specs="$DEVKITPRO/libnx/switch.specs" -Wl,--gc-sections \
  tests/hardware/mesh-real/mesh_real_cert.c src/runtime/nvn_mesh_exec.c src/runtime/nvn_mesh_bind.c \
  src/runtime/nvn_mesh_arena.c src/runtime/nvn_mesh_session.c src/common/mesh_nvn.c \
  src/common/mesh_binding.c src/common/mesh_pack.c src/common/mesh_plan.c src/common/codec.c src/common/util.c \
  -L"$DEKO_LIB" -L"$DEVKITPRO/portlibs/switch/lib" -L"$DEVKITPRO/libnx/lib" -ldeko3d -lnx -lm \
  -o "$OUT/mesh-real-cert.elf"
"$TOOLS/nacptool" --create "Mesh Real-Shader Certification" "Ounce2NX contributors" "0.1.3" "$OUT/mesh-real-cert.nacp"
"$TOOLS/elf2nro" "$OUT/mesh-real-cert.elf" "$SD/mesh-real-cert.nro" --nacp="$OUT/mesh-real-cert.nacp"
if [ -n "${O2N_REAL_PACK_DIR:-}" ]; then
  cp "$O2N_REAL_PACK_DIR/shaders.mesh.pack" "$O2N_REAL_PACK_DIR/shaders.pack" "$SD/"
else
  echo "warning: O2N_REAL_PACK_DIR not set; copy shaders.mesh.pack and shaders.pack into $SD manually" >&2
fi
(cd "$SD" && sha256sum mesh-real-cert.nro > SHA256SUMS)
git rev-parse HEAD > "$SD/COMMIT" 2>/dev/null || true
echo "Copy $OUT/switch/mesh-real-cert to sd:/switch/mesh-real-cert"
