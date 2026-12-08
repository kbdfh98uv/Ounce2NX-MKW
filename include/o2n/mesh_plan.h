#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* Experimental portable mesh staging contract. Not yet wired to NVN/Deko3D. */
#define O2N_MESH_MAX_ARENA (32u * 1024u * 1024u)
#define O2N_MESH_MAX_BATCH_TASKS 256u
#define O2N_MESH_MAX_CHILDREN 32u /* provisional MKW reference bound; reject overflow */
typedef struct {
    uint32_t children, payload_bytes, vertices, primitives, topology, vertex_stride, primitive_stride;
} O2nMeshLimits;
typedef struct {
    uint32_t tasks, mesh_capacity, payload, counts, map, vertices, primitives, indices, mesh_counts, prefix, draw_indices, args, bytes;
} O2nMeshBatch;
typedef struct { uint32_t task, child; } O2nMeshGroup;
/* Largest safe nonempty batch (or false for invalid inputs / insufficient budget).
 * For a zero task count, return a zero layout. Offsets are 256-byte aligned.
 * Includes worst-case output; no silent truncation. Caller owns arena and fences. */
bool o2n_mesh_plan(const O2nMeshLimits *l, uint32_t tasks, uint32_t budget, O2nMeshBatch *out);
/* Stable CPU oracle for the GPU compact shader. Counts must be within child_limit.
 * Returns false without writing output if any count/offset/capacity is invalid. */
bool o2n_mesh_compact(const uint32_t *counts, uint32_t tasks, uint32_t first_task,
                      uint32_t child_limit, O2nMeshGroup *map, uint32_t capacity, uint32_t *used);
