#pragma once

#include <stdbool.h>
#include <stdint.h>

#define O2N_NVN_DRAW_TEXTURE_WORDS 13u

typedef struct {
    int32_t dst, size, src;
    int64_t step;
} O2nNvnDrawTextureAxis;

static inline bool o2n_nvn_draw_texture_axis(float d0, float d1, float s0, float s1,
                                            O2nNvnDrawTextureAxis *axis)
{
    if (d0 > d1) {
        const float d = d0, s = s0;
        d0 = d1;
        d1 = d;
        s0 = s1;
        s1 = s;
    }
    const double dst = (double)d0 * 4096.0;
    const double end = (double)d1 * 4096.0;
    const double size = end - dst;
    const double src = (double)s0 * 4096.0;
    const double src_end = (double)s1 * 4096.0;
    /* Ordered comparisons reject non-finite inputs before integer conversion. */
    if (!(dst >= INT32_MIN && end <= INT32_MAX && size >= 0 && size <= INT32_MAX &&
          src >= INT32_MIN && src <= INT32_MAX && src_end >= INT32_MIN && src_end <= INT32_MAX)) {
        return false;
    }
    const int32_t size_fixed = (int32_t)size;
    const double step = size_fixed ? ((double)s1 - s0) / ((double)d1 - d0) * 0x1p32 : 0.0;
    if (!(step >= -0x1p63 && step < 0x1p63)) {
        return false;
    }
    *axis = (O2nNvnDrawTextureAxis){(int32_t)dst, size_fixed, (int32_t)src, (int64_t)step};
    return true;
}

/* Maxwell 3D DRAW_TEXTURE occupies byte methods 0x1080..0x10ac. A single
   increasing packet writes the 20.12 rectangles, 32.32 gradients and
   sampler/texture indices before the final SRC_Y method starts the draw.
   Register reference: Ryujinx 4930dce, ThreedClassState.cs / DrawManager.cs. */
static inline bool o2n_nvn_draw_texture_packet(uint32_t texture, uint32_t sampler,
                                               const float dst[4], const float src[4],
                                               uint32_t out[O2N_NVN_DRAW_TEXTURE_WORDS])
{
    O2nNvnDrawTextureAxis x, y;
    if (!o2n_nvn_draw_texture_axis(dst[0], dst[2], src[0], src[2], &x) ||
        !o2n_nvn_draw_texture_axis(dst[1], dst[3], src[1], src[3], &y)) {
        return false;
    }
    /* A valid empty rectangle emits no methods. */
    if (!x.size || !y.size) {
        out[0] = 0;
        return true;
    }
    out[0] = (1u << 29) | (12u << 16) | (0x1080u / 4u);
    out[1] = (uint32_t)x.dst;
    out[2] = (uint32_t)y.dst;
    out[3] = (uint32_t)x.size;
    out[4] = (uint32_t)y.size;
    out[5] = (uint32_t)x.step;
    out[6] = (uint32_t)((uint64_t)x.step >> 32);
    out[7] = (uint32_t)y.step;
    out[8] = (uint32_t)((uint64_t)y.step >> 32);
    out[9] = sampler;
    out[10] = texture;
    out[11] = (uint32_t)x.src;
    out[12] = (uint32_t)y.src;
    return true;
}
