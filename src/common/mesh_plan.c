#include "o2n/mesh_plan.h"
#include <string.h>

static bool span(uint64_t *end, uint64_t size, uint32_t budget, uint32_t *offset)
{
    uint64_t at = (*end + 255u) & ~UINT64_C(255);
    if (at > budget || size > budget - at) return false;
    *offset = (uint32_t)at;
    *end = at + size;
    return true;
}

static bool layout(const O2nMeshLimits *l, uint32_t tasks, uint32_t budget, O2nMeshBatch *b)
{
    uint64_t end = 0, m = (uint64_t)tasks * l->children;
    /* Bounds in plan() keep all products within uint64_t. */
    O2nMeshBatch x = {0};
    x.tasks = tasks; x.mesh_capacity = (uint32_t)m;
    if (!span(&end, (uint64_t)tasks * l->payload_bytes, budget, &x.payload) ||
        !span(&end, (uint64_t)tasks * 4, budget, &x.counts) ||
        !span(&end, m * sizeof(O2nMeshGroup), budget, &x.map) ||
        !span(&end, m * l->vertices * l->vertex_stride, budget, &x.vertices) ||
        !span(&end, m * l->primitives * l->primitive_stride, budget, &x.primitives) ||
        !span(&end, m * l->primitives * l->topology * 4, budget, &x.indices) ||
        !span(&end, m * 4, budget, &x.mesh_counts) ||
        !span(&end, m * 4, budget, &x.prefix) ||
        !span(&end, m * l->primitives * l->topology * 4, budget, &x.draw_indices) ||
        !span(&end, 64, budget, &x.args)) return false;
    end = (end + 255u) & ~UINT64_C(255);
    if (end > budget) return false;
    x.bytes = (uint32_t)end; *b = x; return true;
}

bool o2n_mesh_plan(const O2nMeshLimits *l, uint32_t tasks, uint32_t budget, O2nMeshBatch *out)
{
    if (!out) return false;
    memset(out, 0, sizeof *out);
    if (!l || !budget || budget > O2N_MESH_MAX_ARENA || !l->children ||
        l->children > O2N_MESH_MAX_CHILDREN || !l->vertices || l->vertices > 65535 ||
        !l->primitives || l->primitives > 65535 || l->topology < 1 || l->topology > 3 ||
        !l->vertex_stride || (l->vertex_stride & 3) || (l->primitive_stride & 3)) return false;
    if (!tasks) return true;
    uint32_t lo = 1, hi = tasks < O2N_MESH_MAX_BATCH_TASKS ? tasks : O2N_MESH_MAX_BATCH_TASKS;
    /* Unaligned bytes provide a cheap upper bound on useful probes. Every
     * actual layout still includes all padding and is validated below. */
    if (budget < 64) return false;
    uint64_t bytes_per_task = (uint64_t)l->payload_bytes + 4 +
        (uint64_t)l->children * (sizeof(O2nMeshGroup) + 8u +
            (uint64_t)l->vertices * l->vertex_stride +
            (uint64_t)l->primitives * (l->primitive_stride + (uint64_t)l->topology * 8u));
    uint64_t available = budget - 64u;
    if (hi * bytes_per_task > available)
        hi = (uint32_t)(available / bytes_per_task);
    if (!hi) return false;
    if (layout(l, hi, budget, out)) return true;
    --hi; /* already rejected; retain the largest valid smaller layout */
    while (lo <= hi) {
        uint32_t mid = lo + (hi - lo) / 2;
        O2nMeshBatch candidate;
        if (layout(l, mid, budget, &candidate)) { *out = candidate; lo = mid + 1; }
        else hi = mid - 1;
    }
    return out->tasks != 0;
}

bool o2n_mesh_compact(const uint32_t *counts, uint32_t tasks, uint32_t first_task,
                      uint32_t child_limit, O2nMeshGroup *map, uint32_t capacity, uint32_t *used)
{
    if (!used) return false;
    *used = 0;
    if (tasks > O2N_MESH_MAX_BATCH_TASKS || !child_limit || child_limit > O2N_MESH_MAX_CHILDREN ||
        (tasks && (!counts || first_task > UINT32_MAX - (tasks - 1)))) return false;
    uint32_t n = 0;
    for (uint32_t t = 0; t < tasks; ++t) {
        if (counts[t] > child_limit || counts[t] > capacity - n) return false;
        n += counts[t];
    }
    if (n && !map) return false;
    uint32_t i = 0;
    for (uint32_t t = 0; t < tasks; ++t)
        for (uint32_t c = 0; c < counts[t]; ++c) map[i++] = (O2nMeshGroup){first_task + t, c};
    *used = n; return true;
}
