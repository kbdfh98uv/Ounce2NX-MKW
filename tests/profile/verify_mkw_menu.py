#!/usr/bin/env python3
"""Private MKW 917504 MAIN-only shader check and optional PR #1 word comparison.

The temporary subset is never installed. No RomFS, console or keys required.
"""

import argparse
import collections
import hashlib
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import mkw_exefs_audit as modules
import mkw_first_boot as boot
from o2n_shextract import nso_image

PATCH_SHA = "f715a7012aab67acf6c84216f95997c5e922fe53845d0895b7662135f1673be7"


def compare(path, exefs):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != PATCH_SHA:
        raise ValueError("expected the original PR #1 nested patch")
    rows = re.findall(
        rb"^\+(?:scene_size|patch) = (main|sdk)\+(0x[0-9a-f]+) (0x[0-9a-f]{8}) ",
        raw,
        re.MULTILINE,
    )
    if len(rows) != 11 or len({(module, offset) for module, offset, _ in rows}) != 11:
        raise ValueError("incomplete contribution comparison")
    matches = 0
    for name in ("main", "sdk"):
        data = nso_image(exefs / name)
        for module, offset, expected in rows:
            if module.decode() == name:
                matches += modules.u32(data, int(offset, 16)) == int(expected, 16)
        if name == "main":
            pair = b"".join(struct.pack("<I", int(row[2], 16)) for row in rows[:2])
            print("Original 1.0.0 render instruction pairs in MAIN", data.count(pair))
    print(f"Original words matched at PR addresses {matches}/{len(rows)}")
    if matches:
        raise ValueError("unexpected direct match, review the comparison")


def test_main(exefs, xlate):
    shaders = ROOT / "tools/shaders"
    with tempfile.TemporaryDirectory(prefix="mkw-main-") as tmp:
        work = Path(tmp)
        extraction = work / "extract"
        # scan_file reads exactly one module even if an adjacent modules/
        # folder exists. Keep linked graphics programs for varying analysis.
        from o2n_shextract import STAGES, scan_file

        (extraction / "parts").mkdir(parents=True)
        _, part, index, skipped, programs, _ = scan_file(
            (0, str(exefs / "main"), "main", None, str(extraction))
        )
        if skipped or collections.Counter(row[0] for row in index.values()) != {
            "vs": 11,
            "ps": 29,
        }:
            raise ValueError("unexpected embedded inventory")
        with (extraction / "shaders.tsv").open("w") as f:
            f.write("key\tstage\tpart\toffset\tcontrol\tcode\tsource\n")
            for key, (stage, pos, nctl, ncode, source) in sorted(index.items()):
                f.write(f"{key}\t{stage}\t{part}\t{pos}\t{nctl}\t{ncode}\t{source}\n")
        with (extraction / "programs.tsv").open("w") as f:
            f.write("\t".join(STAGES[:5]) + "\n")
            for program in sorted(programs):
                f.write("\t".join(program) + "\n")
        pack = work / "shaders.pack"
        subprocess.run(
            [
                sys.executable,
                "-I",
                shaders / "o2n_shbuild.py",
                "-j",
                "2",
                "--profile",
                boot.PROFILE,
                "--pack",
                pack,
                "--xlate",
                xlate,
                extraction,
                work / "build",
            ],
            check=True,
        )
        actual = boot.pack_inventory(pack)
        if actual != boot.expected_inventory(extraction / "shaders.tsv"):
            raise ValueError("embedded shader keys or DKSH stages do not match")
        if boot.compiler_report(pack, len(actual))["pack_uam_current"] is not True:
            raise ValueError("stale or missing compiler receipt")
        print(
            f"PASS {len(actual)} embedded DKSH modules and {len(programs)} input program pairs"
        )
        print(
            "MAIN only. Private RomFS shaders and hardware execution remain untested."
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("exefs", type=Path)
    cli.add_argument("--contribution", type=Path, help="PR #1 nested patch, read only")
    cli.add_argument(
        "--xlate", type=Path, default=ROOT / "external/xlate/o2n_xlate.dll"
    )
    args = cli.parse_args()
    report = modules.audit(
        args.exefs, boot.identity._profile_values(boot.PROFILE)["patch"]
    )
    print(
        "Verified",
        report["verified_segments"],
        "segments and",
        report["verified_patch_words"],
        "original 1.8.0 patch words",
        flush=True,
    )
    if args.contribution:
        compare(args.contribution, args.exefs)
    test_main(args.exefs, args.xlate)
