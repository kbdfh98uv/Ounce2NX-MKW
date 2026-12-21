"""Summarize one local MKW runtime log without exporting raw lines or addresses."""

import argparse
import json
import re
from pathlib import Path

BUILD = re.compile(r"I Ounce2NX \S+ runtime \(build ([a-f0-9]+)\)")
PROFILE = re.compile(
    r"I boot profile: update (\d+), 5 module IDs, \d+ patches and \d+ cave words match"
)
COPY = re.compile(
    r"I NVN: present (\d+) \(texture slot (\d+), copied\); (\d+) deko3d errors so far, uptime (\d+) ms"
)
SOURCE = re.compile(
    r"I NVN: present (\d+) window slot (\d+), (\d+) color draws issued since window init, "
    r"(\d+)/(\d+) valid source samples, (\d+) differ from first \(low 24 bits\)"
)
GRID = re.compile(
    r"I NVN: present (\d+): the game picture has (\d+) of (\d+) grid samples not black "
)
STOP = re.compile(
    r"I game stopped: ([^()]+) \(.*\) at (main\+0x[0-9a-f]+) on thread \d+"
)
MEMORY = re.compile(
    r"I memory final: physical kernel total (\d+) MiB, used (\d+) MiB, free (\d+) MiB;"
)
DENIED = re.compile(r"E NVN: memory pool (\d+): no room to map ")


def inspect(lines):
    """Require a copied texture, complete nonuniform RGB grid and matching draw evidence."""
    report = {
        "runtime": None,
        "update": None,
        "first_frame": None,
        "last_logged_copy": None,
        "stop": None,
    }
    copies, probes, denied = {}, {}, set()
    closed = False
    for line in lines:
        line = line.rstrip()
        if m := BUILD.fullmatch(line):
            if report["runtime"] is not None:
                raise ValueError("Use a single boot log")
            report["runtime"] = m[1]
        elif m := PROFILE.fullmatch(line):
            report["update"] = int(m[1])
        elif m := STOP.fullmatch(line):
            report["stop"] = {"reason": m[1], "site": m[2]}
            closed = True
        elif m := MEMORY.match(line):
            total, used, free = map(int, m.groups())
            report["final_mib"] = {"total": total, "used": used, "free": free}
        elif line.startswith(("E crash #", "I game stopped:")):
            closed = True
        elif closed:
            continue
        elif m := DENIED.match(line):
            denied.add(int(m[1]))
        elif m := COPY.fullmatch(line):
            n, slot, errors, ms = map(int, m.groups())
            if not n or not slot or n in copies:
                raise ValueError("Ambiguous NVN presentation sequence")
            copies[n] = {
                "present": n,
                "slot": slot,
                "deko3d_errors": errors,
                "uptime_ms": ms,
            }
            report["last_logged_copy"] = copies[n]
        elif m := SOURCE.fullmatch(line):
            n, slot, draws, valid, total, different = map(int, m.groups())
            if (
                n in copies
                and copies[n]["slot"] == slot
                and draws
                and valid == total == 32 * 18
                and 0 < different < total
            ):
                probes[n] = {"draws": draws, "samples": valid, "different": different}
        elif m := GRID.match(line):
            n, lit, total = map(int, m.groups())
            first = report["first_frame"]
            if (
                n in probes
                and total == probes[n]["samples"]
                and 0 < lit <= total
                and (first is None or n < first["present"])
            ):
                report["first_frame"] = {**copies[n], **probes[n], "nonblack": lit}
    if not report["runtime"] or report["update"] != 917504:
        raise ValueError("Missing runtime header or verified update 917504 profile")
    report["gpu_pool_ids_denied"] = len(denied)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    args = parser.parse_args()
    try:
        with args.log.open(encoding="utf-8-sig", errors="replace") as stream:
            print(json.dumps(inspect(stream), indent=2))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
