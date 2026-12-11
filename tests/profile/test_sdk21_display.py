"""Exercise the actual VI hooks without libnx or a proprietary SDK."""
import os
import pathlib
import re
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]


class DisplayCapabilities(unittest.TestCase):
    def test_sdr_fixed_refresh_and_output_bounds(self):
        source = (ROOT / "src/runtime/gfx.c").read_text()
        names = ("hk_vi_query_vrr", "hk_vi_query_hdr", "hk_vi_query_paper_white",
                 "hk_vi_clear_swap_ext")
        funcs = "\n".join(re.search(r"^static (?:uint32_t|void) " + name +
                                    r"\(.*?\n\}", source, re.M | re.S)[0] for name in names)
        code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
static uint32_t g_display;
#define RC_BAD_INPUT 1234
''' + funcs + r'''
int main(void) {
    bool flags[3]={true,true,true};
    uint32_t formats[3]={0xabcdef,0xabcdef,0xabcdef};
    uint16_t words[3]={0xabab,0xabab,0xabab};
    assert(hk_vi_query_vrr(&flags[1], &g_display)==0);
    assert(flags[0] && !flags[1] && flags[2]);
    flags[1]=true;
    assert(hk_vi_query_vrr(&flags[1],0)==0x272 && flags[1]);
    assert(hk_vi_query_vrr(0,&g_display)==RC_BAD_INPUT);
    assert(hk_vi_query_hdr(&flags[1],&formats[1],&words[1],&g_display)==0);
    assert(flags[0] && !flags[1] && flags[2]);
    assert(formats[0]==0xabcdef && !formats[1] && formats[2]==0xabcdef);
    assert(words[0]==0xabab && !words[1] && words[2]==0xabab);
    flags[1]=true; formats[1]=7; words[1]=99;
    assert(hk_vi_query_hdr(&flags[1],&formats[1],&words[1],0)==0x272);
    assert(flags[1] && formats[1]==7 && words[1]==99);
    assert(hk_vi_query_hdr(&flags[1],0,&words[1],&g_display)==RC_BAD_INPUT);
    assert(flags[1] && words[1]==99);
    assert(hk_vi_query_paper_white(&words[1],&g_display)==0x272);
    assert(words[0]==0xabab && !words[1] && words[2]==0xabab);
    words[1]=77;
    assert(hk_vi_query_paper_white(&words[1],0)==0x272 && words[1]==77);
    assert(hk_vi_query_paper_white(0,&g_display)==RC_BAD_INPUT);
    hk_vi_clear_swap_ext(0);
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp)
            (p / "test.c").write_text(code)
            subprocess.run([os.environ.get("CC", "cc"), "-std=c11", "-O2", "-Wall",
                            "-Wextra", "-Werror", str(p / "test.c"), "-o", str(p / "test")],
                           cwd=ROOT, check=True)
            subprocess.run([str(p / "test")], check=True)


if __name__ == "__main__":
    unittest.main()
