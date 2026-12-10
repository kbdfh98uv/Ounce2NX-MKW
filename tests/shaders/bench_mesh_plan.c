/* Synthetic CPU planner benchmark; no GPU or game timing.
 * cc -O2 -Iinclude tests/shaders/bench_mesh_plan.c src/common/mesh_plan.c -o /tmp/mesh-plan-bench
 * Run with 0 (ample), 1 (small mixed budgets), or 2 (one byte below full fit).
 * Compare the checksums, then the median milliseconds over alternating runs.
 */
#define _POSIX_C_SOURCE 199309L
#include "o2n/mesh_plan.h"
#include <inttypes.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

enum { CASES = 1024, PROBES = 4000000 };

int main(int argc, char **argv)
{
    if (argc != 2 || strlen(argv[1]) != 1 || argv[1][0] < '0' || argv[1][0] > '2') {
        fprintf(stderr, "usage: %s 0|1|2\n", argv[0]);
        return 2;
    }
    int mode = argv[1][0] - '0';
    O2nMeshLimits limits[CASES];
    uint32_t tasks[CASES], budgets[CASES];
    for (unsigned i = 0; i < CASES; ++i) {
        limits[i] = (O2nMeshLimits){1+i%32, 32+i%53*4, 4+i%47, 4+i%37, 1+i%3, 16+i%9*4, (i%5)*4};
        tasks[i] = 1 + i % 256;
        budgets[i] = O2N_MESH_MAX_ARENA;
        if (mode == 1) budgets[i] = 256 + (i*5521u) % (2u << 20);
        if (mode == 2) {
            O2nMeshBatch b;
            if (!o2n_mesh_plan(limits+i, tasks[i], budgets[i], &b) || b.tasks != tasks[i]) return 1;
            budgets[i] = b.bytes - 1;
        }
    }
    struct timespec start, end;
    uint64_t checksum = 0;
    if (clock_gettime(CLOCK_MONOTONIC, &start)) return 1;
    for (unsigned n = 0; n < PROBES; ++n) {
        unsigned i = n % CASES;
        O2nMeshBatch b;
        bool ok = o2n_mesh_plan(limits+i, tasks[i], budgets[i], &b);
        checksum += ok + b.bytes + b.tasks + b.vertices + b.draw_indices + b.args;
    }
    if (clock_gettime(CLOCK_MONOTONIC, &end)) return 1;
    double ms = (end.tv_sec-start.tv_sec)*1e3 + (end.tv_nsec-start.tv_nsec)/1e6;
    printf("%.3f %" PRIu64 "\n", ms, checksum);
    return 0;
}
