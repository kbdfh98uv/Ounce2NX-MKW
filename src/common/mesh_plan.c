#include "o2n/mesh_plan.h"
#include <string.h>

static uint32_t region(uint32_t *end, uint32_t size)
{
    uint32_t at = *end;
    *end = at + ((size + 255u) & ~255u);
    return at;
}

static bool layout(const O2nMeshLimits *l, uint32_t tasks, uint32_t budget, O2nMeshBatch *b)
{
    /* plan() limits each probe's unpadded total to budget (at most 32 MiB).
     * Ten regions add at most 10 * 255 bytes of padding, so the final
     * aligned end and every intermediate offset fit in uint32_t. */
    uint32_t end = 0, m = tasks * l->children;
    uint32_t index_bytes = m * l->primitives * l->topology * 4u;
    O2nMeshBatch x;
    x.tasks = tasks; x.mesh_capacity = m;
    x.payload = region(&end, tasks * l->payload_bytes);
    x.counts = region(&end, tasks * 4u);
    x.map = region(&end, m * (uint32_t)sizeof(O2nMeshGroup));
    x.vertices = region(&end, m * l->vertices * l->vertex_stride);
    x.primitives = region(&end, m * l->primitives * l->primitive_stride);
    x.indices = region(&end, index_bytes);
    x.mesh_counts = region(&end, m * 4u);
    x.prefix = region(&end, m * 4u);
    x.draw_indices = region(&end, index_bytes);
    x.args = region(&end, 64u);
    if (end > budget) return false;
    x.bytes = end; *b = x; return true;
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
    /* Alignment sometimes rules out only the largest candidate. Probe
     * its predecessor before searching much smaller candidates. */
    if (--hi == 0) return false;
    if (layout(l, hi, budget, out)) return true;
    --hi; /* both larger candidates were rejected */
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
