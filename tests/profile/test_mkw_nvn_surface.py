"""Synthetic dispatch and identity tests; no game data."""
import json
import pathlib
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from mkw_nvn_surface import classify, matrix, reports_matrix, resolver_slots, crossrefs

RUNTIME = '''S2(nvnStub, S2_X)
static void nvnUnsupported(Cmd *c, int arg)
{
    (void)arg;
    unsupported(c, U_X);
}
static void nvnPartial(Cmd *c, int arg)
{
    if (arg > 0) {
        unsupported(c, U_X);
    }
}
static const Entry g_entries[] = {
    E(nvnReal), E(nvnStub), EI("nvnIgnored"),
    E(nvnUnsupported), E(nvnPartial),
    {"nvnAlias", (void *)&nvnReal},
};'''
STATE = '''const O2nNvnEntry o2n_nvn_state_entries[] = {
    E(nvnState),
};'''
GFX = '''static void *nvn_proc(const char *name)
{
    void *fn = o2n_nvn_lookup(name);
    if (!fn && g_native_cpu_sdk) {
        if (o2n_strcmp(name, "nvnNativeSize") == 0) {
            fn = (void *)(uintptr_t)(g_native_cpu_sdk + O2N_NVN_CPU_SIZE_RVA);
        } else if (o2n_strcmp(name, "nvnNativeConvert") == 0) {
            fn = (void *)(uintptr_t)(g_native_cpu_sdk + O2N_NVN_CPU_CONVERT_RVA);
        }
    }
    if (o2n_strcmp(name, "nvnDeviceGetProcAddress") == 0) {
        return (void *)(uintptr_t)&hk_nvn_get_proc_address;
    }
    return fn;
}'''


class Surface(unittest.TestCase):
    def test_classification(self):
        self.assertEqual(classify(RUNTIME, STATE, GFX), {
            "nvnReal": "runtime", "nvnStub": "s2_stub", "nvnIgnored": "ignored",
            "nvnAlias": "alias", "nvnState": "state", "nvnDeviceGetProcAddress": "special",
            "nvnUnsupported": "unsupported_command", "nvnPartial": "runtime",
            "nvnNativeSize": "native_cpu_forward", "nvnNativeConvert": "native_cpu_forward",
        })

    def test_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            classify(RUNTIME, STATE.replace("nvnState", "nvnReal"), GFX)
        with self.assertRaisesRegex(ValueError, "unrecognized"):
            classify(RUNTIME.replace('E(nvnReal)', 'NEW(nvnReal)'), STATE, GFX)
        with self.assertRaisesRegex(ValueError, "resolver changed"):
            classify(RUNTIME, STATE, "")
        with self.assertRaisesRegex(ValueError, "native CPU resolver changed"):
            classify(RUNTIME, STATE, GFX.replace("!fn && g_native_cpu_sdk", "g_native_cpu_sdk"))
        with self.assertRaisesRegex(ValueError, "unrecognized native CPU route"):
            classify(RUNTIME, STATE, GFX.replace("O2N_NVN_CPU_SIZE_RVA", "0x1234"))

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

    def test_reports_archive(self):
        ids = {name: f'{i:064x}' for i, name in enumerate(('main', 'rtld', 'sdk', 'subsdk0', 'subsdk1'))}
        modules = [{"module": name, "build_id": build_id} for name, build_id in ids.items()]
        header = "idx\tname\tname_rva\tpointer_slot\tsdk_rva\tmain_string_xrefs\n"
        tsv = header + "1\tnvnNativeSize\t0x20\t0x40\t0x50\t2\n0\tnvnReal\t0x21\t0x48\t0x60\t1\n"
        entries = classify(RUNTIME, STATE, GFX)
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "reports.zip"

            def archive(tsv, modules, member):
                with zipfile.ZipFile(path, "w") as z:
                    z.writestr("inventory.json", json.dumps({"modules": modules}))
                    z.writestr(member, tsv)

            for member in ("catalog/nvn2.tsv", "catalog\\nvn2.tsv"):
                with self.subTest(member=member):
                    archive(tsv, modules, member)
                    rows, _ = reports_matrix(path, entries, ids, 2)
                    self.assertEqual(rows, [(0, 'nvnReal', '0x60', 1, 'runtime', 'unknown'),
                                            (1, 'nvnNativeSize', '0x50', 2, 'native_cpu_forward', 'unknown')])
            with zipfile.ZipFile(path, "a") as z:
                z.writestr("catalog/nvn2.tsv", tsv)
            with self.assertRaisesRegex(ValueError, "expected one reports archive member"):
                reports_matrix(path, entries, ids, 2)
            archive(tsv, modules + modules[:1], "catalog/nvn2.tsv")
            with self.assertRaisesRegex(ValueError, "build IDs"):
                reports_matrix(path, entries, ids, 2)
            archive(tsv, [{**row, "build_id": "wrong"} if row["module"] == "subsdk1" else row
                          for row in modules], "catalog/nvn2.tsv")
            with self.assertRaisesRegex(ValueError, "build IDs"):
                reports_matrix(path, entries, ids, 2)
            archive(tsv.replace("1\tnvnNativeSize", "0\tnvnNativeSize"), modules, "catalog/nvn2.tsv")
            with self.assertRaisesRegex(ValueError, "catalog entries"):
                reports_matrix(path, entries, ids, 2)
            archive(tsv.replace("nvnNativeSize", "nvnReal"), modules, "catalog/nvn2.tsv")
            with self.assertRaisesRegex(ValueError, "catalog entries"):
                reports_matrix(path, entries, ids, 2)

            command = [sys.executable, str(ROOT / "scripts/mkw_nvn_surface.py")]
            result = subprocess.run([*command, "private.sqlite", "--reports-zip", str(path)],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn("not allowed with argument", result.stderr)
            result = subprocess.run([*command, "--reports-zip", str(path), "--pseudocode-root", tmp,
                                     "--resolver-rva", "0x99", "--crossrefs-output", "refs.tsv"],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn("cross-reference mode requires a SQLite catalog", result.stderr)

    def test_resolver_reference_dedup_and_fail_closed(self):
        with sqlite3.connect(":memory:") as db:
            db.executescript("""
                CREATE TABLE code_strings(module,rva,text);
                CREATE TABLE relocations(module,rva,kind,addend);
                CREATE TABLE static_refs(module,site,source_function,target);
                CREATE TABLE ghidra_refs(module,site,caller,target);
                INSERT INTO code_strings VALUES ('main',16,'Real'),('main',32,'nvnStub');
                INSERT INTO relocations VALUES ('main',256,1027,512),('main',264,1027,520);
                INSERT INTO static_refs VALUES ('main',4096,100,256),('main',4097,200,512),
                    ('main',4098,99,512),('sdk',4099,100,512);
                INSERT INTO ghidra_refs VALUES ('main',4096,100,512),('main',4100,200,256),
                    ('main',4101,NULL,512),('main',4102,99,256);
                """)
            source = """v=(*param_2)(param_1,&DAT_10); *DAT_100 = v;
                        v=(*param_2)(param_1,&DAT_20); *DAT_108 = v;"""
            slots = resolver_slots(db, 99, source, ["nvnReal", "nvnStub"])
            self.assertEqual(slots, {"nvnReal": (16,256,512), "nvnStub": (32,264,520)})
            rows = [(0,"nvnReal","0x10",1,"runtime","unknown"),
                    (1,"nvnStub","0x20",1,"s2_stub","unknown")]
            refs = crossrefs(db, rows, 99, slots)
            self.assertEqual(refs[0][7:10], (4,2,"0x64;0xc8"))
            self.assertEqual(refs[1][7:10], (0,0,""))
            with self.assertRaisesRegex(ValueError,"coverage mismatch"):
                resolver_slots(db,99,source,["nvnReal"])
            with self.assertRaisesRegex(ValueError,"duplicate"):
                resolver_slots(db,99,source+source,["nvnReal","nvnStub"])
            db.execute("INSERT INTO relocations VALUES ('main',256,1027,900)")
            with self.assertRaisesRegex(ValueError,"ambiguous"):
                resolver_slots(db,99,source,["nvnReal","nvnStub"])

    def test_checkout_tables_parse(self):
        # Detect changes in registration grammar, not a frozen count of APIs.
        entries = classify(*[(ROOT / p).read_text() for p in (
            'src/runtime/nvn.c', 'src/common/nvn_state.c', 'src/runtime/gfx.c')])
        self.assertEqual(entries['nvnDeviceGetProcAddress'], 'special')
        self.assertEqual(entries['nvnEventBuilderGetStorage'], 'state')
        self.assertEqual(entries['nvnDeviceConvertCooperativeVectorMatrix'], 'native_cpu_forward')
        self.assertEqual(entries['nvnCommandBufferBeginTransformFeedback'], 'unsupported_command')


if __name__ == '__main__':
    unittest.main()
