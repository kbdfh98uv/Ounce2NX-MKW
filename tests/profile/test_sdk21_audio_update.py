"""Exercise real IPC audio update layout, revision conversion and pool mapping."""
import os
import pathlib
import re
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]


class AudioUpdate(unittest.TestCase):
    def test_update_layout_and_no_partial_conversion(self):
        source = (ROOT / "src/runtime/ipc.c").read_text()
        # Extract production code, not a separate model of the checks.
        start = source.index("#define AUD_REV_MASK ")
        end = source.index("static void aud_revision(O2nIpcCall *c, void *msg, size_t cap)", start)
        block = source[start:end]
        code = r'''
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
typedef struct {
    const char *name;
    struct { uint32_t cmd; } req;
    uint64_t audio_pools_addr, audio_pools_size;
    uint8_t *audio_update;
    uint32_t audio_revision;
    bool arg_changed;
} O2nIpcCall;
static uint32_t o2n_rd32(const void *p) { uint32_t n;memcpy(&n,p,4);return n; }
static uint64_t o2n_rd64(const void *p) { uint64_t n;memcpy(&n,p,8);return n; }
static void o2n_wr32(void *p,uint32_t n) { memcpy(p,&n,4); }
static void wr64(void *p,uint64_t n) { memcpy(p,&n,8); }
static void log_noop(const char *s,...) {(void)s;}
#define O2N_INFO log_noop
#define O2N_ERR log_noop
static uint8_t packet[160];
static uint64_t read_limit=sizeof(packet),write_limit=sizeof(packet);
static bool span(uint64_t addr,uint64_t n,uint64_t limit) {
    uint64_t base=(uintptr_t)packet;
    return addr>=base && addr-base<=limit && n<=limit-(addr-base);
}
static bool readable(uint64_t a,uint64_t n) {return span(a,n,read_limit);}
static bool writable(uint64_t a,uint64_t n) {return span(a,n,write_limit);}
static bool (*g_readable)(uint64_t,uint64_t)=readable;
static bool (*g_writable)(uint64_t,uint64_t)=writable;
''' + block + r'''
static unsigned commits;
static uint32_t commit(uint64_t a,uint64_t n) {
    assert(a==0x100000 && n==0x4000);commits++;return 0;
}
static void visit(void *ctx, uint64_t a, uint64_t n) {
    assert(a==0x100000 && n==0x4000);
    ++*(unsigned *)ctx;
}
static void update(O2nIpcCall *c, uint64_t addr, uint64_t size) {
    *c = (O2nIpcCall){.name = "audren:u:0", .req = {10}};
    AudUpdate u = {.c = c};
    aud_find_update(&u, addr, size);
    aud_update_buffer(&u);
}
static void init(uint32_t rev) {
    memset(packet,0,sizeof(packet));
    o2n_wr32(packet,rev);
    o2n_wr32(packet+4,16);
    o2n_wr32(packet+8,32);
    o2n_wr32(packet+0x3c,112);
    o2n_wr32(packet+64,rev);
    wr64(packet+80,0x100000);
    wr64(packet+88,0x4000);
    o2n_wr32(packet+96,4);
    read_limit=write_limit=sizeof(packet);commits=0;
}
int main(void) {
    O2nIpcCall c;
    const uint32_t s2=0x3f764552,s1=0x3f564552;
    o2n_ipc_set_commit(commit);
    for(unsigned digit='1';digit<='?';digit++) {
        init((digit<<24)|AUD_REV_S2);
        assert(aud_update_layout(packet,sizeof(packet)));
        assert(aud_rev_fix(packet));
        assert(o2n_rd32(packet)==((digit<<24)|AUD_REV_S1));
    }
    init(s2);
    update(&c,(uintptr_t)packet,sizeof(packet));
    assert(c.arg_changed&&commits==1&&o2n_rd32(packet)==s1&&o2n_rd32(packet+64)==s1);
    unsigned held = 0;
    assert(o2n_ipc_audio_attach_ranges(&c, visit, &held) && held == 1);
    aud_restore_update(&c);
    assert(!c.audio_update && o2n_rd32(packet)==s2 && o2n_rd32(packet+64)==s2);
    init(s1);
    update(&c,(uintptr_t)packet,112);
    assert(!c.arg_changed&&commits==1);
    for(unsigned k=0;k<8;k++){
        init(s2);
        switch(k){
            case 0:o2n_wr32(packet+4,12);break;
            case 1:o2n_wr32(packet+8,31);break;
            case 2:o2n_wr32(packet+0x3c,113);break;
            case 3:o2n_wr32(packet+64,s1);break;
            case 4:o2n_wr32(packet+12,UINT32_MAX);break;
            case 5:o2n_wr32(packet,0x40764552);o2n_wr32(packet+64,0x40764552);break;
            case 6:read_limit=64;break;
            case 7:break;
        }
        uint8_t before[sizeof(packet)];memcpy(before,packet,sizeof(packet));
        update(&c,(uintptr_t)packet,k==7?111:sizeof(packet));
        assert(!c.arg_changed&&!commits&&!memcmp(before,packet,sizeof(packet)));
    }
    init(s2);write_limit=64;
    update(&c,(uintptr_t)packet,sizeof(packet));
    assert(!c.arg_changed&&commits==1&&o2n_rd32(packet)==s2&&o2n_rd32(packet+64)==s2);
    init(s2);read_limit=80;
    update(&c,(uintptr_t)packet,sizeof(packet));
    assert(c.arg_changed&&!commits); /* header readable, pool section not */
    assert(!o2n_ipc_audio_attach_ranges(&c, visit, &held) && held == 1);
    init(s2);
    update(&c,UINT64_MAX-32,128);
    assert(!c.arg_changed&&!commits);
    AudUpdate u = {.c = &c};
    aud_find_update(&u,(uintptr_t)packet,sizeof(packet));
    aud_find_update(&u,(uintptr_t)packet,sizeof(packet));
    aud_update_buffer(&u);
    assert(!c.arg_changed&&!commits && !c.audio_pools_size);
    init(0x30764552);assert(!aud_rev_fix(packet));
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp)
            (p/"test.c").write_text(code)
            subprocess.run([os.environ.get("CC","cc"),"-std=c11","-O2","-Wall","-Wextra","-Werror",
                            str(p/"test.c"),"-o",str(p/"test")],cwd=ROOT,check=True)
            subprocess.run([str(p/"test")],check=True)


if __name__ == "__main__":
    unittest.main()
