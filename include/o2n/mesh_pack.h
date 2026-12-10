#pragma once
#include "o2n/mesh_plan.h"
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* Experimental private mesh pack; independent of O2NSHPK1. Little endian.
 * The caller owns file access, resident index storage and lazy module buffers.
 * No GPU execution or implicit support advertisement. */
#define O2N_MP_NAME "shaders.mesh.pack"
#define O2N_MP_MAGIC "O2NMSPK1"
#define O2N_MP_MAGIC_INDIRECT "O2NMSPK2"
#define O2N_MP_HEADER 112u
#define O2N_MP_MODULE 64u
#define O2N_MP_PROGRAM 136u
#define O2N_MP_MAX_MODULES 256u
#define O2N_MP_MAX_PROGRAMS 512u
#define O2N_MP_MAX_INDEX (O2N_MP_HEADER+O2N_MP_MAX_MODULES*O2N_MP_MODULE+O2N_MP_MAX_PROGRAMS*O2N_MP_PROGRAM)
#define O2N_MP_MAX_FILE (256u*1024u*1024u)
#define O2N_MP_MAX_DKSH (8u*1024u*1024u)
#define O2N_MP_NONE UINT32_MAX
enum { O2N_MP_TASK=1,O2N_MP_MESH,O2N_MP_VERTEX,O2N_MP_COMPACT,O2N_MP_PREFIX,O2N_MP_SCATTER,O2N_MP_INDIRECT };
typedef bool (*O2nMpRead)(void *ctx,uint32_t off,void *dst,size_t len);
typedef struct { uint32_t role,off,dksh,bind,c1,scratch,shared,local; uint8_t digest[32]; } O2nMpModule;
typedef struct {
    uint64_t task_key,mesh_key,pixel_key;
    uint32_t task,mesh,vertex;
    O2nMeshLimits limits;
    uint32_t primitive_mode;
    uint8_t pixel_sha256[32]; /* original translated GLSL identity, not DKSH proof */
    uint8_t pixel_entry_sha256[32]; /* exact external conventional entry */
} O2nMpProgram;
typedef struct {
    const uint8_t *index;
    uint32_t modules,programs,compact,prefix,scatter,cs_scratch,vs_scratch;
    O2nMpRead read; void *ctx;
} O2nMpPack;
/* Probe reads only the header. Then allocate exactly the returned index size.
 * Both operations require exact original main NSO build ID (all 32 bytes). */
bool o2n_mp_probe(O2nMpRead read,void *ctx,uint32_t file_bytes,const uint8_t build[32],uint32_t *index_bytes);
bool o2n_mp_open(O2nMpPack *out,O2nMpRead read,void *ctx,uint32_t file_bytes,const uint8_t build[32],void *index,size_t capacity);
bool o2n_mp_module(const O2nMpPack *p,uint32_t id,O2nMpModule *out);
/* Optional v2 helper; v1 never executes a guest indirect draw. */
uint32_t o2n_mp_indirect(const O2nMpPack *p);
/* Selected program and helper scratch only; no module decode or GPU work.
 * Pass a program from this pack and O2N_MP_NONE for a direct draw. */
bool o2n_mp_scratch_fits(const O2nMpPack *p,const O2nMpProgram *program,uint32_t indirect,uint32_t budget);
/* Pure resident-index binary search; no I/O, no allocations. task_key=0 for direct mesh. */
bool o2n_mp_find(const O2nMpPack *p,uint64_t task,uint64_t mesh,uint64_t pixel,O2nMpProgram *out);
/* Sequential program record access (0..programs-1), same record shape as find. */
bool o2n_mp_program(const O2nMpPack *p,uint32_t id,O2nMpProgram *out);
/* Load exactly one bundle (DKSH then binding bytes then original c1 bytes).
 * Revalidates SHA-256, DKSH and binding structure. A digest inside an untrusted
 * file is not code authentication; caller should verify the private receipt. */
/* Compare once when caching an external conventional pixel entry; no per-draw hash. */
bool o2n_mp_pixel_matches(const O2nMpProgram *p,const void *entry,size_t len);
bool o2n_mp_load(const O2nMpPack *p,uint32_t id,void *dst,size_t capacity);
