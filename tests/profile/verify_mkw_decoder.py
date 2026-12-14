"""Private SDK21 decoder loader check. Pass the owner's verified 1.8.0 ExeFS.

Build the real loader checks against the hook table. Unique synthetic target
addresses substitute for the decoder functions. Only private RAM copies are
rewritten. No module, symbol list or image is saved.
"""

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from mkw_exefs_audit import ORDER, audit

HEADER = """
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "o2n/layout.h"
#include "o2n/log.h"
#include "o2n/util.h"
#include "o2n/vdec.h"
static struct { O2nArenaLayout lay; uint64_t src, dst; } g_b;
static O2nVdecSdk sdk_functions;
void o2n_vdec_set_sdk(const O2nVdecSdk *sdk) { sdk_functions = *sdk; }
void o2n_log(int level, const char *fmt, ...) { (void)level; (void)fmt; }
#define FN(f) (0x200000000ull + 4ull * __COUNTER__)
"""


def verify(exefs):
    report = audit(exefs)
    if report["verified_segments"] != 15:
        raise ValueError("incomplete ExeFS")
    boot = (ROOT / "src/runtime/boot.c").read_text()
    vdec = (ROOT / "src/runtime/vdec.c").read_text()
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "probe.c"
        exe = src.with_suffix("")
        src.write_text(
            HEADER
            + vdec[vdec.index("#define VD_HOOKS(X)") :]
            + boot[
                boot.index("static uint64_t find_sym(") : boot.index(
                    "#define FAIL(", boot.index("static int install_vdec(")
                )
            ]
            + (ROOT / "tests/profile/decoder_loader.c").read_text()
        )
        subprocess.run(
            [
                os.environ.get("CC", "cc"),
                "-std=c11",
                "-O2",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-Iinclude",
                str(src),
                "src/common/util.c",
                "src/common/nso.c",
                "src/common/codec.c",
                "src/runtime/layout.c",
                "src/runtime/hook.c",
                "src/runtime/rewrite.c",
                "-o",
                str(exe),
            ],
            check=True,
            cwd=ROOT,
        )
        subprocess.run([exe, *(exefs / m for m in ORDER)], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exefs", type=Path)
    verify(parser.parse_args().exefs)
