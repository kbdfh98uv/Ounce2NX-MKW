/* Host-only bindings for the private worker replay. Use the production
   INI reader, A57 rewriter, relocation and patch application routines. */
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include "o2n/config.h"
#include "o2n/log.h"
#include "o2n/rewrite.h"

void o2n_log(int level, const char *fmt, ...)
{
    if (level != O2N_LOG_ERROR) {
        return;
    }
    va_list args;
    va_start(args, fmt);
    vfprintf(stderr, fmt, args);
    va_end(args);
    fputc('\n', stderr);
}

long rewrite(void *data, size_t bytes, uint64_t addr, void *stubs, size_t extent, uint64_t here)
{
    O2nRewriteTarget t = {data, bytes / 4, addr, stubs, extent / 4, 0, here};
    O2nRewriteOptions opt = {.scale_ticks = true, .gate_entry = 0x7000000};
    O2nRewriteStats st;
    char err[160];
    if (o2n_rewrite_apply(&t, &opt, &st, err, sizeof(err))) {
        fprintf(stderr, "rewrite failed: %s\n", err);
        return -1;
    }
    return t.patch_used * 4;
}

typedef struct {
    uint32_t main_size, sdk_offset, sdk_size, cave_offset, cave_size;
} Locations;

static uint64_t locate(void *context, const char *name, uint32_t *size)
{
    /* MAIN-relative layout. Zero is reserved for a failed lookup. */
    const Locations *loc = context;
    const uint64_t base = UINT64_C(0x100000000);
    if (!strcmp(name, "main")) {
        if (size) {
            *size = loc->main_size;
        }
        return base;
    }
    if (!strcmp(name, "sdk")) {
        if (size) {
            *size = loc->sdk_size;
        }
        return base + loc->sdk_offset;
    }
    if (!strcmp(name, O2N_PATCH_CAVE)) {
        if (size) {
            *size = loc->cave_size;
        }
        return base + loc->cave_offset;
    }
    return 0;
}

int place(const char *ini, uint8_t *image, uint32_t text_size, uint32_t sdk_offset,
          uint32_t sdk_size, uint32_t *cave, uint32_t cave_offset, uint32_t capacity)
{
    O2nGameInfo gi;
    bool applied[O2N_PATCH_MAX] = {0};
    char err[256];
    if (!o2n_game_info_load(&gi, ini) || gi.patch_bad || gi.code_bad_line ||
        gi.patch_count != 23 || gi.code.count != 205 ||
        o2n_code_clash(&gi.code, gi.patch, gi.patch_count) >= 0) {
        return -1;
    }
    uint32_t bytes = o2n_cave_need(&gi.code, gi.patch, gi.patch_count);
    Locations loc = {text_size, sdk_offset, sdk_size, cave_offset, bytes};
    if (!bytes || bytes > capacity ||
        o2n_patch_branches(gi.patch, gi.patch_count, locate, &loc, err, sizeof(err)) ||
        o2n_code_place(&gi.code, cave, bytes, locate, &loc, err, sizeof(err)) ||
        o2n_patch_apply(image, text_size, 0, 0, "main", gi.patch, gi.patch_count,
                        applied, err, sizeof(err)) != (int)gi.patch_count) {
        return -1;
    }
    return (int)bytes;
}
