"""SDK 21 pointer initialization and its no-device behavior on Switch 1."""

import os
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
FIXTURE = r"""
#include <assert.h>
#include <string.h>
#include "o2n/log.h"
#include "o2n/s2only.h"

void o2n_log(int level, const char *fmt, ...) { (void)level; (void)fmt; }

int main(void)
{
    int width, height;
    uint64_t handle = 0x1234;
    o2n_s2_nmouse_initialize_typed(NULL, 0, 1920, 1080, 1);
    o2n_s2_nmouse_get_ranges(&width, &height);
    assert(width == 1920 && height == 1080);

    o2n_s2_nmouse_set_ranges(1280, 720);
    o2n_s2_nmouse_movement_area(0, 0, 640, 360);
    o2n_s2_nmouse_get_ranges(&width, &height);
    assert(width == 1280 && height == 720);
    assert(!o2n_s2_nmouse_standard(&handle) && handle == 0x1234);

    /* Two actual MAIN consumers read the first sampling number even
       when no samples are returned. Keep the rest of the array untouched. */
    uint8_t samples[16 * 32 + 2];
    uint32_t id = 0, type = 1;
    uint32_t jcms = o2n_s2_jcms_handle(&id, &type);
    o2n_s2_jcms_start(&jcms);
    memset(samples, 0xa5, sizeof(samples));
    assert(o2n_s2_jcms_states(samples + 1, 16, &jcms) == 0);
    assert(samples[0] == 0xa5);
    for (unsigned i = 1; i <= 32; ++i) assert(samples[i] == 0);
    for (unsigned i = 33; i < sizeof(samples); ++i) assert(samples[i] == 0xa5);
    assert(o2n_s2_jcms_states(samples + 33, 0, &jcms) == 0);
    assert(o2n_s2_jcms_states(samples + 33, -1, &jcms) == 0);
    assert(o2n_s2_jcms_states(NULL, 16, &jcms) == 0);
    assert(samples[33] == 0xa5);
    o2n_s2_jcms_stop(&jcms);
    assert(!o2n_s2_nmouse_enable(0, true));
    assert(!o2n_s2_nmouse_enable(handle, false));
    assert(!o2n_s2_nmouse_position(handle, 100, -10));
    o2n_s2_nmouse_finalize();
    o2n_s2_nmouse_get_ranges(&width, &height);
    assert(width == 0 && height == 0);
    return 0;
}
"""


class Sdk21Nmouse(unittest.TestCase):
    def test_configuration_and_standard_handle(self):
        with tempfile.TemporaryDirectory() as temp:
            src = pathlib.Path(temp) / "test.c"
            out = pathlib.Path(temp) / "test"
            src.write_text(FIXTURE)
            subprocess.run([
                os.environ.get("CC", "cc"), "-std=gnu11", "-O2", "-Wall", "-Wextra",
                "-Werror", "-ffunction-sections", "-fdata-sections", "-Iinclude", str(src),
                "src/runtime/s2only.c", "src/common/util.c", "-Wl,--gc-sections", "-o", str(out),
            ], cwd=ROOT, check=True)
            subprocess.run([str(out)], check=True)


if __name__ == "__main__":
    unittest.main()
