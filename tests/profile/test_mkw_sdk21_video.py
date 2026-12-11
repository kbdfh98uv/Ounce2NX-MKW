"""Synthetic checks of the SDK21 ABI families and native decoder handle lifetime."""
import pathlib
import re
import subprocess
import tempfile
import os
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]


def hook_rows():
    source = (ROOT / "src/runtime/vdec.c").read_text()
    table = source.split("#define VD_HOOKS(X)", 1)[1].split("#define X_DEF", 1)[0]
    return {"".join(re.findall(r'"([^"]*)"', names)): (handler, opt == "true")
            for names, handler, opt in re.findall(
                r'X\(((?:"[^"]*"\s*\\?\s*)+),\s*\\?\s*(\w+),\s*(true|false)\)', table)}


class DecoderSdk21(unittest.TestCase):
    def test_modern_sdk_exports_have_handlers_and_alternatives(self):
        rows = hook_rows()
        source = (ROOT / "src/runtime/vdec.c").read_text()
        # Public ABI spellings from SDK21; no binary or decompiled bodies.
        modern = {
            "_ZN2nn5codec36InitializeVp9DecoderByTransferMemoryEPNS0_14Vp9DecoderTypeEPvmmttjNS0_23VideoDecoderInputFormatENS0_24VideoDecoderOutputFormatENS0_22VideoDecoderOutputModeE": "hk_init_vp9_tm",
            "_ZN2nn5codec34InitializeVp9DecoderByRemoteMemoryEPNS0_14Vp9DecoderTypeEmttjNS0_23VideoDecoderInputFormatENS0_24VideoDecoderOutputFormatENS0_22VideoDecoderOutputModeE": "hk_init_vp9_rm",
            "_ZN2nn5codec25MakeDecodeImagePreferenceEttNS0_24VideoDecoderOutputFormatENS0_15ImageTilingModeE": "hk_pref",
            "_ZN2nn5codec26InitializeDecoderImagePoolEPNS0_25VideoDecoderImagePoolTypeEPvmRKNS0_27VideoDecoderImagePreferenceEj": "hk_pool_init_nomode",
            "_ZN2nn5codec33GetVp9DecoderSubmissionReadyEventEPNS0_14Vp9DecoderTypeE": "hk_event_ret",
        }
        groups = source.split("const O2nVdecAbiGroup g_o2n_vdec_abi_groups[]", 1)[1].split("};", 1)[0]
        for symbol, handler in modern.items():
            self.assertEqual(rows.get(symbol), (handler, True))
            self.assertIn(symbol, groups)
        self.assertEqual(rows["_ZN2nn5codec29CalculateVp9DecoderWorkBufferEPmS1_mtt"], ("hk_work", True))
        self.assertEqual(sum(not opt for _, opt in rows.values()), 21)
        boot = (ROOT / "src/runtime/boot.c").read_text()
        self.assertIn("if (!modern && !find_sym", boot)
        self.assertIn("if (!abi_ok) return false", boot)

    def test_handle_encoding_exhaustive_epochs_and_slots(self):
        code = r'''
#include <assert.h>
#include "o2n/vdec_native.h"
int main(void) {
    uint32_t p,s,e;
    for (uint32_t pool=1;pool<=64;pool++) {
        for (uint32_t slot=0;slot<64;slot++) {
            for (uint32_t epoch=1;epoch<=4095;epoch+=4094) {
                uint32_t h=o2n_vd_native_encode(pool,slot,epoch);
                assert(h && o2n_vd_native_decode(h,&p,&s,&e));
                assert(p==pool && s==slot && e==epoch);
            }
        }
    }
    assert(!o2n_vd_native_encode(0,0,1));
    assert(!o2n_vd_native_encode(65,0,1));
    assert(!o2n_vd_native_encode(1,64,1));
    assert(!o2n_vd_native_encode(1,0,0));
    assert(!o2n_vd_native_encode(1,0,4096));
    assert(!o2n_vd_native_decode(0xd7000000,&p,&s,&e));
    assert(!o2n_vd_native_decode(0,&p,&s,&e));
    assert(o2n_vd_native_encode(2,3,1)!=o2n_vd_native_encode(2,3,2));
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp)
            (p / "test.c").write_text(code)
            subprocess.run([os.environ.get("CC", "cc"), "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-I", str(ROOT / "include"), str(p / "test.c"), "-o", str(p / "test")], check=True)
            subprocess.run([str(p / "test")], check=True)

if __name__ == "__main__":
    unittest.main()
