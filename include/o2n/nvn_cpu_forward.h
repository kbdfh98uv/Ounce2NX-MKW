#pragma once
#include <stdbool.h>
#include <stdint.h>

/* These exact-build entries operate on CPU buffers/layouts and never use
   the NVN device object. Keep the original guest implementation and ABI.
   No generic SDK forwarding: any other build keeps the stop stub. */
#define O2N_NVN_CPU_CONVERT_RVA 0x6563e0u
#define O2N_NVN_CPU_CONVERT_SIZE 1964u
#define O2N_NVN_CPU_SIZE_RVA 0x656ea0u
#define O2N_NVN_CPU_SIZE_SIZE 280u
#define O2N_NVN_CPU_SDK_TEXT_BYTES 8650544u
static inline bool o2n_nvn_cpu_sdk_supported(const uint8_t id[32], uint32_t text_off,
                                            uint32_t text_size)
{
    static const uint8_t mkw_sdk[32] = {
        0x7a,0x68,0xb1,0x3d,0x88,0x18,0x37,0x67,0xfb,0x9c,0x7b,0xab,0xff,0xe8,0x9f,0x3d,
        0x36,0x87,0x52,0xe2
    };
    /* Also bounds the audited CPU helpers and memcpy/memset PLT targets. */
    if (!id || text_off != 0 || text_size != O2N_NVN_CPU_SDK_TEXT_BYTES)
        return false;
    for (unsigned i = 0; i < 32; i++) {
        if (id[i] != mkw_sdk[i]) return false;
    }
    return true;
}
