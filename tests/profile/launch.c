/* Exercise the same selection, INI, module layout and profile checks as
   the launcher. No Switch services or guest instructions are executed. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/stat.h>
#include "find_game.h"
#include "boot_profile.h"
#include "worker_profile.h"
#include "o2n/npdm.h"

static O2nGameInfo gi;

static int reject(const char *why)
{
    puts(why);
    return 1;
}

int main(int argc, char **argv)
{
    assert(argc == 3);
    uint64_t title = strtoull(argv[2], NULL, 0);
    char name[O2N_NAME_MAX], dir[O2N_PATH_MAX], path[O2N_PATH_MAX], err[256];
    int match = find_game(argv[1], title, name, sizeof(name), &gi);
    if (match != GAME_FOUND) {
        return reject(match == GAME_CONFLICT ? "duplicate title" : "cannot select title");
    }
    const BootProfile *profile = boot_profile_for(title);
    assert(profile && !boot_profile_for(title ^ 1));
    assert(gi.title_id == title && !gi.patch_bad && !gi.code_bad_line);
    O2nDump dump;
    assert(o2n_path_join(dir, sizeof(dir), argv[1], name));
    if (o2n_dump_discover(dir, &dump, err, sizeof(err))) {
        return reject(err);
    }
    assert(o2n_path_join(path, sizeof(path), dump.exefs, "main.npdm"));
    FILE *f = fopen(path, "rb");
    uint8_t buf[65536];
    assert(f);
    size_t size = fread(buf, 1, sizeof(buf), f);
    fclose(f);
    O2nNpdm npdm;
    assert(!o2n_npdm_parse(buf, size, &npdm, err, sizeof(err)));
    O2nArenaLayout layout = {0};
    for (uint32_t i = 0; i < dump.module_count; ++i) {
        struct stat st;
        assert(o2n_path_join(path, sizeof(path), dump.exefs, dump.modules[i]));
        assert(!stat(path, &st));
        f = fopen(path, "rb");
        O2nNsoHeader h;
        assert(f && !o2n_nso_read_header(f, st.st_size, &h, err, sizeof(err)));
        fclose(f);
        o2n_layout_add(&layout, dump.modules[i], &h);
        if (!strcmp(dump.modules[i], "main")) {
            int policy = worker_profile(h.module_id, gi.patch, gi.patch_count, &gi.code);
            if (policy < 0) {
                return reject("worker hooks");
            }
            if (policy && !worker_cpu_range(&npdm)) {
                return reject("worker core range");
            }
        }
    }
    const char *why = boot_profile_error(profile, &gi, &dump, &layout, npdm.program_id);
    if (why) {
        return reject(why);
    }
    for (uint32_t i = 0; i < layout.count; ++i) {
        const O2nModuleLayout *m = &layout.mod[i];
        struct stat st;
        assert(o2n_path_join(path, sizeof(path), dump.exefs, m->name));
        assert(!stat(path, &st));
        f = fopen(path, "rb");
        uint8_t *image = calloc(1, m->size);
        assert(f && image);
        int rc = o2n_nso_load(&m->hdr, f, st.st_size, image, m->size, err, sizeof(err));
        free(image);
        fclose(f);
        if (rc) {
            return reject(err);
        }
    }
    printf("PASS %s %u modules %u patches %u cave words\n",
           name, layout.count, gi.patch_count, gi.code.count);
    return 0;
}
