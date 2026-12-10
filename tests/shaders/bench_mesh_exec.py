"""Optional Linux PC benchmark; no console or game files required."""
import argparse
import json
import os
import statistics
import subprocess

from test_mesh_exec import Execution

ROUTES = ("direct", "task-direct", "indirect", "task-indirect")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--draws", type=int, default=300000)
    parser.add_argument("--rounds", type=int, default=7)
    args = parser.parse_args()
    if not 1 <= args.draws <= 10000000 or not 1 <= args.rounds <= 100:
        parser.error("draws must be 1–10000000 and rounds must be 1–100")
    if not os.environ.get("O2N_DEKO_INCLUDE"):
        parser.error("set O2N_DEKO_INCLUDE to the directory containing deko3d.h")
    samples = [[] for _ in ROUTES]
    traces = [set() for _ in ROUTES]
    try:
        Execution.setUpClass()
        cmd = Execution.args.copy()
        cmd[1] = Execution.indirect_pack
        for r in range(args.rounds):
            order = range(len(ROUTES))
            for i in order if r % 2 == 0 else reversed(order):
                t, binds, trace = subprocess.check_output(
                    [*cmd, str(13 + i), str(args.draws)], text=True
                ).split()
                samples[i].append(float(t))
                traces[i].add((int(binds), trace))
    finally:
        if hasattr(Execution, "tmp"):
            Execution.tearDownClass()
    result = {}
    for route, times, variants in zip(ROUTES, samples, traces):
        if len(variants) != 1:
            raise RuntimeError(f"inconsistent mock commands in {route}")
        binds, trace = variants.pop()
        result[route] = {"ns_per_draw_median": statistics.median(times),
                         "ns_per_draw_samples": times, "bind_calls": binds, "trace": trace}
    print(json.dumps({"draws_per_round": args.draws, "routes": result}, indent=2))


if __name__ == "__main__":
    main()
