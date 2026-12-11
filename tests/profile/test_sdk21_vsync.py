"""Verify the actual VSync hook and mailbox handle transfer without libnx."""
import os
import pathlib
import re
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]


def func(src, name):
    return re.search(r"^(?:static )?(?:void|uint32_t) " + name + r"\(.*?\n\}", src, re.M | re.S)[0]


class Vsync(unittest.TestCase):
    def test_real_handle_attach_and_timeout_ownership(self):
        src = (ROOT / "src/runtime/gfx.c").read_text()
        code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#define O2N_ERR(...) ((void)0)
#define RC_BAD_INPUT 123
#define RC_NOT_INITIALIZED 456
#define O2N_GFX_OP_GET_VSYNC 4
#define O2N_GFX_OPEN_TIMEOUT_MS 5000
static struct {uint32_t reply_handle;} g_mb;
static bool g_stuck;
static uint32_t closed, close_calls;
static void svcCloseHandle(uint32_t h) {closed=h;close_calls++;}
static uint32_t g_display, result, returned, calls, attached, last_handle;
static void (*g_attach_readable_event)(void *,uint32_t,bool,int);
static uint32_t gfx_call_impl(uint32_t op,uint64_t a,uint64_t b,uint32_t timeout,uint32_t *reply) {
    assert(op==4&&!a&&!b&&timeout==5000);
    calls++; if(!result)*reply=returned; return result;
}
static void attach(void *out,uint32_t handle,bool owned,int mode) {
    assert(owned && mode==1 && handle==returned);
    *(uint32_t *)out=handle; attached++; last_handle=handle;
}
''' + "\n".join(func(src, n) for n in ("drop_reply_handle", "o2n_gfx_reply_handle",
                                      "o2n_gfx_set_attach_readable_event", "hk_vi_get_vsync")) + r'''
int main(void){
    uint32_t out=0xabcdef;
    assert(hk_vi_get_vsync(&out,&g_display)==RC_NOT_INITIALIZED && !calls);
    o2n_gfx_set_attach_readable_event((uintptr_t)attach);
    assert(hk_vi_get_vsync(0,&g_display)==RC_BAD_INPUT && !calls);
    assert(hk_vi_get_vsync(&out,0)==0xc72 && !calls);
    result=0x4567;
    assert(hk_vi_get_vsync(&out,&g_display)==result && !attached && out==0xabcdef);
    result=0;returned=0;
    assert(hk_vi_get_vsync(&out,&g_display)==RC_NOT_INITIALIZED && !attached);
    returned=0x1234;
    assert(hk_vi_get_vsync(&out,&g_display)==0 && out==returned && last_handle==returned);
    assert(attached==1 && calls==3);
    /* Normal transfer; caller takes the reply before releasing the lock. */
    o2n_gfx_reply_handle(1);
    assert(__atomic_exchange_n(&g_mb.reply_handle,0,__ATOMIC_SEQ_CST)==1 && !close_calls);
    /* Reply precedes timeout. */
    o2n_gfx_reply_handle(2);
    __atomic_store_n(&g_stuck,true,__ATOMIC_SEQ_CST);drop_reply_handle();
    assert(closed==2 && close_calls==1 && !g_mb.reply_handle);
    /* Timeout precedes reply: service drops the late handle. */
    drop_reply_handle();o2n_gfx_reply_handle(3);
    assert(closed==3 && close_calls==2 && !g_mb.reply_handle);
    drop_reply_handle();assert(close_calls==2);
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp);(p/"test.c").write_text(code)
            subprocess.run([os.environ.get("CC","cc"),"-std=c11","-O2","-Wall","-Wextra","-Werror",
                            str(p/"test.c"),"-o",str(p/"test")],cwd=ROOT,check=True)
            subprocess.run([str(p/"test")],check=True)
        block=src[src.index("static uint32_t gfx_call_impl("):src.index("bool o2n_gfx_stuck(")]
        self.assertLess(block.index("*reply = __atomic_exchange_n"),block.index("unlock(&g_mb.lock)"))
        self.assertIn("drop_reply_handle()",block)

    def test_service_uses_real_vi_event(self):
        src=(ROOT/"src/runtime/gfx_service.c").read_text()
        block = src[src.index("static ViDisplay g_boot_display;"):
                    src.index("static Result serve(")]
        code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#define O2N_ERR(...) ((void)0)
#define R_SUCCEEDED(rc) ((rc) == 0)
#define R_FAILED(rc) ((rc) != 0)
#define MAKERESULT(module, code) 456
typedef uint32_t Result;
typedef struct { uint64_t display_id; bool initialized; } ViDisplay;
typedef struct { uint32_t revent; } Event;
static Result open_rc, event_rc;
static uint32_t open_count, event_count, replies, last_reply, handle;
static Result __real_viOpenDisplay(const char *name, ViDisplay *out) {
    open_count++;
    if (!open_rc) *out = (ViDisplay){!strcmp(name, "Default") ? 74u : 99u, true};
    return open_rc;
}
static Result viGetDisplayVsyncEvent(ViDisplay *display, Event *event) {
    assert(display->initialized && display->display_id == 74);
    event_count++;
    if (!event_rc) event->revent = handle;
    return event_rc;
}
static void o2n_gfx_reply_handle(uint32_t h) {
    replies++;
    last_reply = h;
}
''' + block + r'''
int main(void) {
    ViDisplay display = {0};
    assert(get_vsync_handle() == 456 && !event_count);
    assert(__wrap_viOpenDisplay("Internal", &display) == 0);
    assert(get_vsync_handle() == 456 && !event_count);
    open_rc = 0x1272;
    assert(__wrap_viOpenDisplay("Default", &display) == 0x1272);
    assert(get_vsync_handle() == 456 && !event_count);
    open_rc = 0;
    assert(__wrap_viOpenDisplay("Default", &display) == 0);
    display.initialized = false;

    event_rc = 0x272;
    assert(get_vsync_handle() == 0x272 && !replies);
    event_rc = 0;
    assert(get_vsync_handle() == 456 && !replies);
    handle = 31;
    assert(get_vsync_handle() == 0 && replies == 1 && last_reply == 31);
    handle = 32;
    assert(get_vsync_handle() == 0 && replies == 2 && last_reply == 32);
    assert(open_count == 3 && event_count == 4);
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp)
            (p / "test.c").write_text(code)
            subprocess.run([os.environ.get("CC", "cc"), "-std=c11", "-Wall", "-Wextra",
                            "-Werror", str(p / "test.c"), "-o", str(p / "test")], check=True)
            subprocess.run([str(p / "test")], check=True)


if __name__=="__main__":
    unittest.main()
