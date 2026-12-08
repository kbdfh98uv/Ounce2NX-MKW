#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
"${CC:-cc}" -std=gnu11 -O2 -ffunction-sections -fdata-sections -Iinclude \
  tests/memory/profile.c src/common/{config,util,patch,peek,pgate,bisect}.c \
  -Wl,--gc-sections -o "$tmp/test"
"$tmp/test" "$tmp/game.ini"
