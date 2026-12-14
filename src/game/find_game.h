/* Launcher only. The filesystem's enumeration order must never decide
   which copy of a title supplies code or settings. */
#pragma once
#include <dirent.h>
#include <string.h>
#include "o2n/config.h"
#include "o2n/util.h"

enum { GAME_MISSING, GAME_FOUND, GAME_CONFLICT, GAME_UNREADABLE };

static int find_game(const char *root, uint64_t pid, char *folder, size_t folder_sz, O2nGameInfo *gi)
{
    DIR *dir = opendir(root);
    if (!dir) {
        return GAME_MISSING;
    }
    int result = GAME_MISSING;
    char selected[O2N_PATH_MAX];
    struct dirent *e;
    while ((e = readdir(dir)) != NULL) {
        if (e->d_name[0] == '.') {
            continue;
        }
        char base[O2N_PATH_MAX], path[O2N_PATH_MAX];
        if (!o2n_path_join(base, sizeof(base), root, e->d_name) ||
            !o2n_path_join(path, sizeof(path), base, O2N_GAME_INFO_NAME) ||
            !o2n_game_info_load(gi, path) || gi->title_id != pid) {
            continue;
        }
        if (result == GAME_FOUND) {
            result = GAME_CONFLICT;
            break;
        }
        if (strlen(e->d_name) >= folder_sz) {
            result = GAME_UNREADABLE;
            break;
        }
        o2n_strlcpy(folder, e->d_name, folder_sz);
        o2n_strlcpy(selected, path, sizeof(selected));
        result = GAME_FOUND;
    }
    closedir(dir);
    /* Reuse the one large static buffer while scanning. Reload the unique
       match because a later game.ini may have overwritten that buffer. */
    if (result == GAME_FOUND && (!o2n_game_info_load(gi, selected) || gi->title_id != pid)) {
        return GAME_UNREADABLE;
    }
    return result;
}
