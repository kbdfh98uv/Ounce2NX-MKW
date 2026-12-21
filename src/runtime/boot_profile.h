/* Launcher only, after parsing the selected SD files and before mapping
   modules. Detect mixed updates and stale or damaged patch instructions.
   This is a consistency check, not authentication of user-provided data. */
#pragma once
#include <string.h>
#include "o2n/codec.h"
#include "o2n/layout.h"

typedef struct {
    uint64_t title, program;
    uint32_t version, heap_mib, chunk_kib, share_kib;
    uint32_t small_pool_budget_kib; /* compiled-in limit, zero by default */
    uint8_t modules[32], plan[32];
} BootProfile;

static const BootProfile *boot_profile_for(uint64_t title)
{
    static const BootProfile profiles[] = {
#include "../../games/mario-kart-world/versions/917504/first-boot.inc"
    };
    for (size_t i = 0; i < sizeof(profiles) / sizeof(profiles[0]); ++i) {
        if (profiles[i].title == title) {
            return &profiles[i];
        }
    }
    return NULL;
}

/* Use only the parsed execution fields. Exclude struct padding, notes,
   private clocks and settings. All numeric fields are little-endian u32. */
static void hash_boot_patch(O2nSha256 *hash, const O2nPatch *p)
{
    const uint32_t fields[] = {p->offset, p->old_word, p->new_word,
                               p->option, p->branch, p->target_offset};
    o2n_sha256_update(hash, p->module, strlen(p->module) + 1);
    o2n_sha256_update(hash, fields, sizeof(fields));
    o2n_sha256_update(hash, p->target, strlen(p->target) + 1);
}

static const char *boot_profile_error(const BootProfile *profile, const O2nGameInfo *gi,
                                      const O2nDump *dump, const O2nArenaLayout *layout,
                                      uint64_t program)
{
    if (program != profile->program || dump->exefs_version != profile->version ||
        dump->romfs_version != profile->version) {
        return "guest program ID or ExeFS/RomFS update differs from this title";
    }
    if (gi->memory != O2N_MEMORY_LAZY_REQUIRED || gi->mem_bad_line ||
        gi->lazy_heap_mib != profile->heap_mib || gi->lazy_chunk_kib != profile->chunk_kib ||
        gi->gpu_pool_share_kib != profile->share_kib) {
        return "game.ini memory or GPU pool settings differ from the boot profile";
    }
    /* These settings live outside patch[] and the cave. They can install
       additional hooks, change memory visibility or suppress real work
       even with an identical patch digest. Keep passive logging available. */
    if (gi->game_log_count || gi->probe_count || gi->has_present_gate ||
        gi->has_scene_gpu_time || gi->scene_site_count) {
        return "game.ini adds hooks or scene patches outside the boot profile";
    }
    if (gi->nvn_discard_pool || gi->bisect_n || gi->shader_swap_count ||
        gi->shader_depth_off_count || gi->romfs_hide_count) {
        return "game.ini overrides resources, shaders or draws outside the boot profile";
    }
    if (gi->cached_pools != O2N_CACHED_POOLS_UNCACHED || gi->async_submit_off ||
        gi->barrier_l2 != O2N_BARRIER_L2_OFF || gi->tiled_cache != O2N_TILED_CACHE_OFF ||
        gi->bind_cache != O2N_BIND_CACHE_OFF || gi->clear_skip != O2N_CLEAR_SKIP_ON ||
        gi->timestamps != O2N_TS_NS) {
        return "game.ini GPU cache, submission or timing differs from the boot profile";
    }
    O2nSha256 hash;
    uint8_t digest[32];
    o2n_sha256_init(&hash);
    for (uint32_t i = 0; i < layout->count; ++i) {
        const O2nModuleLayout *m = &layout->mod[i];
        if ((m->hdr.flags & 0x38) != 0x38) {
            return "boot profile requires all three segment hashes on every module";
        }
        o2n_sha256_update(&hash, m->name, strlen(m->name) + 1);
        o2n_sha256_update(&hash, m->hdr.module_id, sizeof(m->hdr.module_id));
    }
    o2n_sha256_final(&hash, digest);
    if (memcmp(digest, profile->modules, sizeof(digest))) {
        return "ExeFS module names or build IDs differ from the boot profile";
    }
    /* worker_profile already checks each expected word is present. Include
       the original and replacement values plus every unresolved branch. */
    const O2nCode *c = &gi->code;
    const uint32_t counts[] = {gi->patch_count, c->branch_count, c->bytes, c->count};
    o2n_sha256_init(&hash);
    o2n_sha256_update(&hash, counts, sizeof(counts));
    for (uint32_t i = 0; i < gi->patch_count; ++i) {
        hash_boot_patch(&hash, &gi->patch[i]);
    }
    for (uint32_t i = 0; i < c->branch_count; ++i) {
        hash_boot_patch(&hash, &c->branch[i]);
    }
    o2n_sha256_update(&hash, c->word, c->bytes);
    o2n_sha256_final(&hash, digest);
    return memcmp(digest, profile->plan, sizeof(digest))
               ? "game.ini patch words or branches differ from the boot profile"
               : NULL;
}
