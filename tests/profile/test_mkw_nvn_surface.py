"""Synthetic dispatch and identity tests; no game data."""
import pathlib
import sqlite3
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from mkw_nvn_surface import classify, matrix

RUNTIME = '''S2(nvnStub, S2_X)
static const Entry g_entries[] = {
    E(nvnReal), E(nvnStub), EI("nvnIgnored"),
    {"nvnAlias", (void *)&nvnReal},
};'''
STATE = '''const O2nNvnEntry o2n_nvn_state_entries[] = {
    E(nvnState),
};'''
GFX = '''if (o2n_strcmp(name, "nvnDeviceGetProcAddress") == 0) {
    return (void *)(uintptr_t)&hk_nvn_get_proc_address;
}'''


class Surface(unittest.TestCase):
    def test_classification(self):
        self.assertEqual(classify(RUNTIME, STATE, GFX), {
            "nvnReal": "runtime", "nvnStub": "s2_stub", "nvnIgnored": "ignored",
            "nvnAlias": "alias", "nvnState": "state", "nvnDeviceGetProcAddress": "special",
        })

    def test_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            classify(RUNTIME, STATE.replace("nvnState", "nvnReal"), GFX)
        with self.assertRaisesRegex(ValueError, "unrecognized"):
            classify(RUNTIME.replace('E(nvnReal)', 'NEW(nvnReal)'), STATE, GFX)
        with self.assertRaisesRegex(ValueError, "resolver changed"):
            classify(RUNTIME, STATE, "")

    def test_identity_and_execution_unknown(self):
        with sqlite3.connect(":memory:") as db:
            db.executescript('''CREATE TABLE modules(module, build_id);
                CREATE TABLE nvn2(idx, name, sdk_rva, main_string_xrefs);
                INSERT INTO modules VALUES ('sdk', 'synthetic');
                INSERT INTO nvn2 VALUES (0, 'nvnReal', 16, 3), (1, 'nvnMissing', 32, 0);''')
            entries = classify(RUNTIME, STATE, GFX)
            with self.assertRaisesRegex(ValueError, "build IDs"):
                matrix(db, entries, {'sdk': 'wrong'}, 2)
            rows, extra = matrix(db, entries, {'sdk': 'synthetic'}, 2)
            self.assertEqual([r[4:] for r in rows], [('runtime', 'unknown'), ('missing', 'unknown')])
            self.assertIn('nvnStub', extra)
            with self.assertRaisesRegex(ValueError, "catalog entries"):
                matrix(db, entries, {'sdk': 'synthetic'}, 3)

    def test_checkout_tables_parse(self):
        # Detect changes in registration grammar, not a frozen count of APIs.
        entries = classify(*[(ROOT / p).read_text() for p in (
            'src/runtime/nvn.c', 'src/common/nvn_state.c', 'src/runtime/gfx.c')])
        self.assertEqual(entries['nvnDeviceGetProcAddress'], 'special')
        self.assertEqual(entries['nvnEventBuilderGetStorage'], 'state')


if __name__ == '__main__':
    unittest.main()
