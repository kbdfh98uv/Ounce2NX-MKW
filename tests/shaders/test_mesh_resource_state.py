"""Revisioned mesh resource state: standalone host test, no SDK or game data."""
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SOURCE = r'''
#include "o2n/mesh_binding.h"
#include <assert.h>
#include <string.h>

typedef struct {
    uint8_t data[32768];
    uint32_t used, calls, limit;
} Page;
static bool upload(void *ctx,const void *data,uint32_t n,O2nMbExtent *out) {
    Page *p=ctx;
    if(n>p->limit-p->used)return false;
    assert(!(p->used&255u)&&!(n&255u));
    memcpy(p->data+p->used,data,n);
    *out=(O2nMbExtent){0x100000u+p->used,n,0};
    p->used+=n;p->calls++;return true;
}
static uint32_t word(const Page *p,O2nMbExtent e,unsigned off) {
    uint32_t x;
    memcpy(&x,p->data+(e.addr-0x100000u)+off,4);
    return x;
}
int main(void) {
    O2nMbStage a={0},b={0};O2nMbRevision ra={0},rb={0};
    O2nMbPush push={0};uint64_t pr=0;
    O2nMbBankCache ca={0},cb={0};O2nMbPrivate pa={0},pb={0};
    Page p={.limit=32768};
    const uint8_t plan[]={'O','2','N','M','R','B','0','1',6,3,0,0,
        0,1,1,0,0,0,0,0,0,2,3,0,0,0,0,0,0,3,4,0,0,0,0,0};
    unsigned mask=0;
    assert(o2n_mb_bank_mask(plan,sizeof plan,6,&mask)&&mask==7);
    assert(!o2n_mb_bank_mask(plan,sizeof plan,7,&mask));
    assert(!o2n_mb_bank_mask(plan,sizeof plan-1,6,&mask));
    assert(o2n_mb_capture_buffer(&a,&ra,true,0,0x200000,256)&&ra.c0==1);
    assert(o2n_mb_capture_buffer(&a,&ra,true,0,0x200000,256)&&ra.c0==1);
    assert(o2n_mb_capture_buffer(&a,&ra,false,0,0x300000,256)&&ra.c0==1);
    assert(o2n_mb_capture_handle(&a,&ra,0,0,0x100000055ull)&&ra.c2==1);
    assert(o2n_mb_capture_handle(&a,&ra,0,0,0x55)&&ra.c2==1);
    assert(!o2n_mb_capture_handle(&a,&ra,0,32,7)&&ra.c2==1);
    uint8_t bytes[]={1,2,3};
    assert(o2n_mb_capture_push(&push,&pr,1,7,sizeof bytes,bytes)&&pr==1);
    assert(o2n_mb_capture_push(&push,&pr,1,7,sizeof bytes,bytes)&&pr==1);
    assert(!o2n_mb_capture_push(&push,&pr,1,255,sizeof bytes,bytes)&&pr==1);
    assert(!o2n_mb_banks(&ca,6,7,&a,&ra,0,NULL,0,upload,&p,&pa)&&!p.calls);
    pa.support=(O2nMbExtent){0x900000,256,0};
    assert(o2n_mb_banks(&ca,6,7,&a,&ra,0,&push,pr,upload,&p,&pa)&&p.calls==3);
    assert(pa.support.addr==0x900000&&word(&p,pa.c0,0x670)==0x200000);
    assert(word(&p,pa.c2,0x20)==0x55);
    assert(!memcmp(p.data+pa.push.addr-0x100000+256+7,bytes,sizeof bytes));
    O2nMbPrivate old=pa;
    for(unsigned i=0;i<10000;i++)
        assert(o2n_mb_banks(&ca,6,7,&a,&ra,0,&push,pr,upload,&p,&pa));
    assert(p.calls==3&&!memcmp(&old,&pa,sizeof old));
    assert(o2n_mb_capture_handle(&a,&ra,1,0,9));
    assert(o2n_mb_banks(&ca,6,7,&a,&ra,0,&push,pr,upload,&p,&pa)&&p.calls==4);
    assert(pa.c0.addr==old.c0.addr&&pa.push.addr==old.push.addr&&pa.c2.addr!=old.c2.addr);
    assert(word(&p,old.c2,0x120)==0&&word(&p,pa.c2,0x120)==9);
    assert(o2n_mb_banks(&ca,6,7,&a,&ra,5,&push,pr,upload,&p,&pa)&&p.calls==5);
    assert(word(&p,pa.c0,0x644)==5&&word(&p,old.c0,0x644)==0);
    assert(o2n_mb_capture_buffer(&b,&rb,true,0,0x400000,512));
    assert(o2n_mb_banks(&cb,7,1,&b,&rb,0,NULL,0,upload,&p,&pb)&&p.calls==6);
    assert(word(&p,pb.c0,0x770)==0x400000&&word(&p,pb.c0,0x670)==0);
    assert(!pb.c2.addr&&!pb.push.addr);
    assert(!o2n_mb_capture_buffer(&a,&ra,true,0,0x200000,UINT64_MAX));
    old=pa;
    assert(!o2n_mb_banks(&ca,6,7,&a,&ra,5,&push,pr,upload,&p,&pa)&&p.calls==6);
    assert(!memcmp(&pa,&old,sizeof old));
    assert(o2n_mb_capture_buffer(&a,&ra,true,0,0,0));
    p.limit=p.used;
    assert(!o2n_mb_banks(&ca,6,7,&a,&ra,5,&push,pr,upload,&p,&pa)&&p.calls==6);
    assert(!memcmp(&pa,&old,sizeof old));
    p.limit=32768;
    assert(o2n_mb_banks(&ca,6,7,&a,&ra,5,&push,pr,upload,&p,&pa)&&p.calls==7);
    assert(!word(&p,pa.c0,0x670));
    /* A new lease must not retain old GPU extents. */
    memset(&ca,0,sizeof ca);p.used=0;p.calls=0;
    assert(o2n_mb_banks(&ca,6,7,&a,&ra,5,&push,pr,upload,&p,&pa)&&p.calls==3);
    ra.c0=UINT64_MAX;
    assert(o2n_mb_banks(&ca,6,1,&a,&ra,5,NULL,0,upload,&p,&pa)&&p.calls==4);
    assert(o2n_mb_banks(&ca,6,1,&a,&ra,5,NULL,0,upload,&p,&pa)&&p.calls==5);
    assert(o2n_mb_banks(&ca,6,0,&a,&ra,5,NULL,0,upload,&p,&pa)&&p.calls==5);
    assert(!pa.c0.addr&&!pa.c2.addr&&!pa.push.addr);
    /* Fail after the first upload. Only the cache may change. */
    pa.c1=(O2nMbExtent){0x910000,256,0};
    pa.aux[8]=(O2nMbExtent){0x920000,64,0};
    old=pa;
    memset(&ca,0,sizeof ca);
    ra.c0=1;
    p.limit=O2N_MB_C0_BYTES;p.used=p.calls=0;
    assert(!o2n_mb_banks(&ca,6,3,&a,&ra,0,NULL,0,upload,&p,&pa));
    assert(p.calls==1&&!memcmp(&pa,&old,sizeof pa));
    p.limit=32768;
    assert(o2n_mb_banks(&ca,6,3,&a,&ra,0,NULL,0,upload,&p,&pa));
    assert(p.calls==2&&pa.c0.addr==0x100000&&pa.c2.addr==0x100000+O2N_MB_C0_BYTES);
    old.c0=pa.c0;old.c2=pa.c2;
    assert(!memcmp(&pa,&old,sizeof pa));
    return 0;
}
'''

class ResourceState(unittest.TestCase):
    def test_capture_and_fenced_bank_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            src = root / "test.c"
            src.write_text(SOURCE)
            exe = root / "test"
            subprocess.run(["cc","-std=c99","-Wall","-Wextra","-Werror","-O2",
                            "-Iinclude",str(src),"src/common/mesh_binding.c",
                            "-o",str(exe)],cwd=ROOT,check=True)
            subprocess.run([str(exe)],check=True)

if __name__ == "__main__":
    unittest.main(verbosity=2)
