"""Exercise descriptor writes using the actual runtime code and a host registry."""
import os
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]


class DescriptorWrite(unittest.TestCase):
    def test_provenance_copy_partial_bounds_and_stale_generation(self):
        source = (ROOT / "src/runtime/nvn.c").read_text()
        runtime = source.split("#define DESC_PROOF_SETS", 1)[1].split(
            "static void write_descriptor_data(", 1)[0]
        code = r'''
#include <assert.h>
#include <string.h>
#include <stdint.h>
#include "o2n/nvn_descriptor_write.h"
#define o2n_memcpy memcpy
#define o2n_memset memset
#define o2n_memcmp memcmp
#define NVN_REG_IDS 8u
#define NVN_REG_PAGE_BITS 2u
#define NVN_REG_PAGE 4u
#define NVN_DPOOL_MAGIC 7
#define NVN_POOL_MAGIC 8
#define NVN_POOL_CPU_NO_ACCESS 1
typedef struct {int tag;} NvnView;
typedef struct {uint32_t used,ok,fini,gen;} NvnTexHost;
typedef struct {uint32_t slot; NvnView view;} NvnRegEntry;
typedef struct {uint32_t magic,flags;uint8_t *mem;uint64_t size;} NvnPool;
typedef struct {const NvnPool *pool;int64_t off;int32_t n;uint32_t magic;} NvnDescPool;
static NvnTexHost hosts[3];
static NvnTexHost *nvn_tex_host(uint32_t slot) {return slot < 3 ? &hosts[slot] : 0;}
static NvnRegEntry entries[2][8];
static NvnRegEntry *g_nvn_reg_dir[2][2] = {
    {entries[0],entries[0]+4},{entries[1],entries[1]+4}
};
static NvnRegEntry *reg_entry(bool image,uint32_t id) {return id < 8 ? &entries[image][id] : 0;}
static uint8_t g_nvn_dummy_tex[32],g_nvn_dummy_samp[32];
static bool g_nvn_dummy_ok = true;
typedef struct {uint32_t value;} O2nSpin;
#define O2N_SPIN_INIT {0}
static void o2n_spin_lock(O2nSpin *p) {assert(!p->value);p->value=1;}
static void o2n_spin_unlock(O2nSpin *p) {assert(p->value);p->value=0;}
static unsigned flushes;
static void cache_flush(const NvnPool *p,int64_t off,uint64_t n) {
    assert(off>=0 && (uint64_t)off+n<=p->size);flushes++;
}
''' + "#define DESC_PROOF_SETS" + runtime + r'''
int main(void) {
    uint8_t mem[128]={0},a[32]={1},b[32]={1,2,3,4},sam[32]={9},unknown[32]={11};
    NvnPool p={.magic=NVN_POOL_MAGIC,.mem=mem,.size=sizeof(mem)};
    NvnDescPool dp={.pool=&p,.n=4,.magic=NVN_DPOOL_MAGIC};
    NvnView v={.tag=123};
    hosts[1]=(NvnTexHost){.used=1,.ok=1,.gen=42};
    desc_proof_record(a,1,1,&v);
    desc_proof_record(b,2,1,&v);
    desc_proof_record(sam,3,0,0);
    assert(desc_write(&dp,0,0,32,a,false));
    assert(!memcmp(mem,a,32) && entries[0][0].slot==1 && entries[0][0].view.tag==123);
    /* Four bytes change a known texture descriptor into a known image. */
    assert(desc_write(&dp,0,0,4,b,false));
    assert(!memcmp(mem,b,32) && entries[1][0].slot==1 && !entries[0][0].slot);
    assert(desc_write(&dp,1,0,32,sam,true) && !memcmp(mem+32,sam,32));
    assert(!desc_write(&dp,1,0,32,unknown,true));
    assert(!desc_write(&dp,1,0,32,a,true));
    assert(!desc_write(&dp,3,0,36,a,false));
    assert(!desc_write(&dp,0,1,4,b,false));
    assert(!desc_write(&dp,0,0,32,mem+4,false));
    assert(!desc_write(&dp,-1,0,32,a,false));
    hosts[1].gen++;
    assert(!desc_write(&dp,2,0,32,a,false));
    assert(!desc_write(&dp,2,0,32,b,false));
    assert(desc_write(&dp,0,0,32,g_nvn_dummy_tex,false));
    assert(!entries[0][0].slot && !entries[1][0].slot);
    /* Unknown second slot is refused before either slot is overwritten. */
    uint8_t both[64]={0};memcpy(both,sam,32);memcpy(both+32,unknown,32);
    assert(!desc_write(&dp,2,0,64,both,true) && mem[64]==0);
    assert(flushes==4);
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp)
            (p / "test.c").write_text(code)
            subprocess.run([os.environ.get("CC", "cc"), "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-I", str(ROOT / "include"), str(p / "test.c"), "-o", str(p / "test")], check=True)
            subprocess.run([str(p / "test")], check=True)

    def test_both_new_names_are_registered(self):
        source = (ROOT / "src/runtime/nvn.c").read_text()
        self.assertIn("E(nvnTexturePoolWriteDescriptorTableData)", source)
        self.assertIn("E(nvnSamplerPoolWriteDescriptorTableData)", source)
        self.assertIn("desc_proof_record(&d, 3, 0, NULL)", source)
        self.assertIn("desc_proof_record(&d, image ? 2 : 1, t->slot, v)", source)
