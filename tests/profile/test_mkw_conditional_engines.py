"""Host encoding and scope regression for NVN2 engine-specific predicates."""
import os
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]


class ConditionalEngines(unittest.TestCase):
    def test_maxwell_packet_and_reset(self):
        code = r'''
#include <assert.h>
#include "o2n/nvn_predicate.h"
int main(void) {
    uint32_t p[4], reset;
    const uint32_t headers[] = {0x20030554, 0x20032554, 0x20036099, 0x20038095};
    const uint32_t resets[] = {0x80010556, 0x80012556, 0x8001609b, 0x80018097};
    for (unsigned e = 0; e < 4; e++) {
        for (unsigned m = 0; m < 2; m++) {
            assert(o2n_nvn_engine_predicate(e, 0x1234567890ull, m, p, &reset));
            assert(p[0] == headers[e] && p[1] == 0x12 && p[2] == 0x34567890);
            assert(p[3] == 3 + m && reset == resets[e]);
        }
    }
    assert(!o2n_nvn_engine_predicate(O2N_PRED_COPY, 0, 0, p, &reset));
    assert(!o2n_nvn_engine_predicate(O2N_PRED_COMPUTE, 0x1001, 0, p, &reset));
    assert(!o2n_nvn_engine_predicate(O2N_PRED_2D, (1ull << 40) - 16, 0, p, &reset));
    assert(o2n_nvn_engine_predicate(O2N_PRED_2D, (1ull << 40) - 32, 1, p, &reset));
    assert(!o2n_nvn_engine_predicate(O2N_PRED_3D, 0x1000, 2, p, &reset));
    assert(!o2n_nvn_engine_predicate(4, 0x1000, 0, p, &reset));
    assert(!o2n_nvn_engine_predicate(O2N_PRED_COPY, 0x1000, 0, p, 0));
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp)
            (p / "predicate.c").write_text(code)
            subprocess.run([os.environ.get("CC", "cc"), "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-I", str(ROOT / "include"), str(p / "predicate.c"),
                            "-o", str(p / "predicate")], check=True)
            subprocess.run([str(p / "predicate")], check=True)

    def test_guest_work_is_scoped_not_internal_work(self):
        entry = (ROOT / "src/runtime/nvn.c").read_text()
        replay = (ROOT / "src/runtime/nvn_dk.c").read_text()
        for kind in ("COMPUTE", "COPY"):
            self.assertIn("put_state(c, ST_" + kind + "_CONDITIONAL, 3, v);", entry)
        for call in (
            "dkCmdBufDispatchCompute(cb, groups[0], groups[1], groups[2]);",
            "dkCmdBufDispatchCompute(cb, r->words[0], r->words[1], r->words[2]);",
            "dkCmdBufDispatchComputeIndirect(cb, r->addr);",
            "dkCmdBufCopyBuffer(cb, r->src, r->dst, (uint32_t)r->size);",
            "dkCmdBufCopyImage(q->cb, sv, &sr, dv, &dr, flags & DkBlitFlag_FlipZ);",
        ):
            i = replay.index(call)
            self.assertIn("predicate_begin(", replay[i-180:i])
            self.assertIn("engine_predicate_end(", replay[i+len(call):i+len(call)+130])
        # Inline seed is staged, and only guest destinations are predicated.
        self.assertIn("dkCmdBufPushData(cb, seed, fill, (uint32_t)done);", replay)
        self.assertIn("dkCmdBufCopyBuffer(cb, seed, r->dst, (uint32_t)done);", replay)
        self.assertIn("guest_destination ? copy_predicate_begin(q, O2N_PRED_COPY) : 0", replay)
        self.assertIn("d3 ? 0 : copy_predicate_begin(q, O2N_PRED_2D)", replay)
        self.assertIn('"clear aliases predicate"', replay)
        self.assertIn("copy_slices(q, sv, s1, 1, 1, &stv, t, 1, 1, bpb, false, false)", replay)
        self.assertIn("copy_slices(q, &dtv, s2, 1, 1, dv, d2, 1, 1, dbpb, false, true)", replay)
        self.assertIn("rs->compute_predicate = 0;", replay)
        self.assertIn("rs->copy_predicate = 0;", replay)


if __name__ == "__main__":
    unittest.main()
