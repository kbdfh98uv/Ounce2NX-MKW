"""Deterministically overlap the two callers of the boot log pump."""

import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

PROBE = r"""
#include "o2n/boot.h"
#include "o2n/log.h"
#include <assert.h>
#include <pthread.h>
#include <string.h>

static unsigned lines;
static pthread_t owner;

static void *watchdog(void *arg)
{
    (void)arg;
    O2N_ERR("watchdog");
    o2n_logfile_pump();
    o2n_logfile_close(); /* Simulate fault cleanup while the owner is still writing. */
    return NULL;
}

static void mirror(const char *line, size_t len)
{
    static const char *const expected[] = {"I first", "I second", "E watchdog", "I final"};
    assert(pthread_equal(owner, pthread_self()));
    assert(lines < 4 && len == strlen(expected[lines]));
    assert(memcmp(line, expected[lines], len) == 0);
    if (++lines == 1) {
        /* The watchdog must return even if the first sink can't advance.
           The first pump then drains the remaining lines in order. */
        pthread_t other;
        assert(!pthread_create(&other, NULL, watchdog, NULL));
        assert(!pthread_join(other, NULL));
        assert(lines == 1);
    }
}

int main(void)
{
    owner = pthread_self();
    assert(o2n_logfile_open("boot.log"));
    o2n_logfile_set_mirror(mirror);
    O2N_INFO("first");
    O2N_INFO("second");
    o2n_logfile_pump();
    assert(lines == 3);
    o2n_logfile_pump();
    O2N_INFO("final");
    o2n_logfile_close();
    assert(lines == 4 && o2n_log_dropped() == 0);
    return 0;
}
"""


class BootLog(unittest.TestCase):
    def test_overlapping_drains(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "probe"
            subprocess.run(
                [
                    "cc",
                    "-std=gnu11",
                    "-O2",
                    "-Wall",
                    "-Werror",
                    "-pthread",
                    "-Iinclude",
                    "src/runtime/logfile.c",
                    "src/common/log.c",
                    "src/common/util.c",
                    "-x",
                    "c",
                    "-",
                    "-o",
                    exe,
                ],
                input=PROBE,
                text=True,
                cwd=ROOT,
                check=True,
            )
            subprocess.run([exe], cwd=tmp, check=True, timeout=10)
            self.assertEqual(
                (Path(tmp) / "boot.log").read_bytes(),
                b"I first\nI second\nE watchdog\nI final\n",
            )


if __name__ == "__main__":
    unittest.main()
