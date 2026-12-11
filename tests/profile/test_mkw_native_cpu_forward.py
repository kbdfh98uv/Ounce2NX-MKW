"""Check exact 1.8.0 SDK pinning of native CPU-only NVN functions."""
import os
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]


class NativeCpuForward(unittest.TestCase):
    def test_sdk_identity_and_text_bounds(self):
        code = r'''
#include <assert.h>
#include "o2n/nvn_cpu_forward.h"
int main(void) {
    uint8_t id[32] = {
        0x7a,0x68,0xb1,0x3d,0x88,0x18,0x37,0x67,0xfb,0x9c,0x7b,0xab,0xff,0xe8,0x9f,0x3d,
        0x36,0x87,0x52,0xe2
    };
    assert(o2n_nvn_cpu_sdk_supported(id, 0, 8650544));
    assert(!o2n_nvn_cpu_sdk_supported(id, 0, 8650540));
    assert(!o2n_nvn_cpu_sdk_supported(id, 4, 8650544));
    for (unsigned i=0; i<32; i++) {
        id[i] ^= 1;
        assert(!o2n_nvn_cpu_sdk_supported(id, 0, 8650544));
        id[i] ^= 1;
    }
    assert(!o2n_nvn_cpu_sdk_supported(0, 0, 8650544));
    assert(O2N_NVN_CPU_CONVERT_RVA == 0x6563e0u);
    assert(O2N_NVN_CPU_SIZE_RVA == 0x656ea0u);
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp)
            (p / "test.c").write_text(code)
            subprocess.run([os.environ.get("CC", "cc"), "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-I", str(ROOT / "include"), str(p / "test.c"), "-o", str(p / "test")], check=True)
            subprocess.run([str(p / "test")], check=True)

    def test_only_whitelisted_names_are_forwarded(self):
        source = (ROOT / "src/runtime/gfx.c").read_text()
        route = source.split("static void *nvn_proc(const char *name)\n{", 1)[1].split("    if (fn)", 1)[0]
        self.assertIn("if (!fn && g_native_cpu_sdk)", route)
        self.assertEqual(route.count('o2n_strcmp(name, "nvn'), 2)
        self.assertIn("nvnDeviceConvertCooperativeVectorMatrix", route)
        self.assertIn("nvnDeviceGetCooperativeVectorMatrixSize", route)
        self.assertNotIn("nvnCommandBufferConvertCooperativeVectorMatrix", route)
