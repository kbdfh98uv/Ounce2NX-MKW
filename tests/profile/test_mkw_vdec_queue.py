"""Portable VP9 queue invariants: actual runtime core, no proprietary input."""
import os
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
C = r'''
#include <assert.h>
#include <string.h>
#include "o2n/vdec_core.h"

int main(void) {
    O2nVdCore c, before;
    O2nVdFilled f = {0};
    O2nVdDropped d = {0};
    bool full;
    int ev;
    uint32_t i, gen;
    o2n_vd_init(&c);
    for (i = 0; i < O2N_VD_FIFO; ++i)
        assert(o2n_vd_register(&c,i,1,i,&full,&f,&d,&ev)==0 && !full);
    before = c;
    assert(o2n_vd_register(&c,8,1,8,&full,&f,&d,&ev)==O2N_VD_RC_BUSY && full);
    assert(!memcmp(&c,&before,sizeof(c)) && !d.n && !f.n);
    assert(o2n_vd_register(&c,0,1,0,&full,&f,&d,&ev)==O2N_VD_RC_BAD_ARG);
    assert(!memcmp(&c,&before,sizeof(c)));
    assert(o2n_vd_release(&c,0,&f,&d,&ev)==O2N_VD_RC_BAD_ARG);
    assert(!memcmp(&c,&before,sizeof(c)));
    assert(o2n_vd_acquire(&c,&i,&gen)==0 && i==0 && gen==1);
    assert(!o2n_vd_sync_reached(&c,i,gen));
    assert(!o2n_vd_sync_reached(&c,i,0));
    assert(!o2n_vd_sync_reached(&c,99,1));
    assert(!o2n_vd_sync_reached(&c,i,2));
    assert(o2n_vd_register(&c,8,1,8,&full,&f,&d,&ev)==0);
    before=c;
    assert(o2n_vd_release(&c,0,&f,&d,&ev)==O2N_VD_RC_BUSY);
    assert(!memcmp(&c,&before,sizeof(c)));
    assert(o2n_vd_acquire(&c,&i,&gen)==0 && i==1);
    assert(o2n_vd_release(&c,0,&f,&d,&ev)==0);
    assert(c.buf[0].gen==2 && !c.buf[0].acquired);
    before=c;
    assert(o2n_vd_release(&c,0,&f,&d,&ev)==O2N_VD_RC_BAD_ARG);
    assert(!memcmp(&c,&before,sizeof(c)));
    /* First remaining pending index is 1, not 0 (released at tail). */
    uint32_t slot, epoch;
    bool reopen;
    O2nVdPacket packet;
    assert(!o2n_vd_submit(&c,100,42,false,&slot,&ev));
    assert(o2n_vd_take(&c,&slot,&packet,&epoch,&reopen));
    o2n_vd_done(&c,epoch,7,384,216,42,false,&f,&d);
    assert(f.n==1 && f.idx[0]==1 && o2n_vd_sync_reached(&c,1,1));
    assert(!o2n_vd_sync_reached(&c,1,2) && !o2n_vd_sync_reached(&c,1,0));
    assert(!o2n_vd_unregister(&c,1,&d));
    assert(!o2n_vd_sync_reached(&c,1,1));
    assert(c.fcount==O2N_VD_FIFO);
    return 0;
}
'''


class VdecQueue(unittest.TestCase):
    def test_capacity_ownership_and_generation(self):
        with tempfile.TemporaryDirectory() as t:
            p = pathlib.Path(t)
            (p / 'test.c').write_text(C)
            subprocess.run([os.environ.get('CC','cc'), '-std=c11','-O2','-Wall','-Wextra','-Werror',
                            '-Iinclude', str(p/'test.c'), 'src/common/vdec_core.c', '-o', str(p/'test')],
                           cwd=ROOT, check=True)
            subprocess.run([str(p/'test')], check=True)


if __name__ == '__main__':
    unittest.main()
