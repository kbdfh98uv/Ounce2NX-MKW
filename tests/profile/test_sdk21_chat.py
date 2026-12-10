"""The offline GameChat path supplies distinct handles for blank camera frames."""

import os
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
CHECK = r"""
#include <assert.h>
#include "o2n/log.h"
#include "o2n/s2only.h"

void o2n_log(int level, const char *message, ...) { (void)level; (void)message; }
void o2n_spin_yield(void) {}

int main(void)
{
    _Alignas(4096) uint8_t work[4096];
    uint32_t video = 0;
    int32_t width, height;

    o2n_s2_chat_initialize();
    assert(!o2n_s2_chat_is_chatting());
    assert(o2n_s2_chat_video_size(384, 216, 3) == sizeof(work));
    assert(o2n_s2_chat_video_size(384, 216, 5) == 0);
    o2n_s2_chat_video_initialize(&video, 384, 216, 3, work, sizeof(work));
    uint32_t first = o2n_s2_chat_video_image(&video, 0);
    uint32_t second = o2n_s2_chat_video_image(&video, 1);
    assert(first && second && first != second);
    assert(!o2n_s2_chat_video_image(&video, -1));
    assert(!o2n_s2_chat_video_image(&video, 3));
    assert(o2n_s2_chat_image_size(second, &width, &height));
    assert(width == 384 && height == 216);

    o2n_s2_chat_video_finalize(&video);
    assert(!video && !o2n_s2_chat_image_size(first, &width, &height));
    o2n_s2_chat_video_initialize(&video, 640, 480, 1, work, sizeof(work));
    uint32_t reused = o2n_s2_chat_video_image(&video, 0);
    assert(reused && reused != first);
    assert(!o2n_s2_chat_image_size(first, &width, &height));
    assert(o2n_s2_chat_image_size(reused, &width, &height));
    assert(width == 640 && height == 480);

    o2n_s2_chat_video_initialize(&video, 384, 216, 3, work, sizeof(work));
    assert(!o2n_s2_chat_image_size(reused, &width, &height));
    o2n_s2_chat_video_finalize(&video);
    o2n_s2_chat_finalize();
    return 0;
}
"""


class Sdk21Chat(unittest.TestCase):
    def test_blank_frame_handles_and_lifetime(self):
        with tempfile.TemporaryDirectory() as temp:
            src = pathlib.Path(temp) / "chat.c"
            out = pathlib.Path(temp) / "chat"
            src.write_text(CHECK)
            subprocess.run([
                os.environ.get("CC", "cc"), "-std=gnu11", "-O2", "-Wall", "-Wextra",
                "-Werror", "-ffunction-sections", "-fdata-sections", "-Iinclude", str(src),
                "src/runtime/s2only.c", "-Wl,--gc-sections", "-o", str(out),
            ], cwd=ROOT, check=True)
            subprocess.run([str(out)], check=True)


if __name__ == "__main__":
    unittest.main()
