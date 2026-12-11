#pragma once

#include <deko3d.h>

/* Private flag shared by the pinned deko3d layout and TIC overrides. */
#define O2N_DK_SPARSE (1u << 30)

#ifdef __cplusplus
extern "C" {
#endif
void o2n_dk_sparse_layout(DkImageLayout *layout, uint32_t tile_width, uint32_t tiled_levels);
#ifdef __cplusplus
}
#endif
