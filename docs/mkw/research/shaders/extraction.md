# Extraction — confirmed gaps

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../../final-status.md).

Ounce2NX tools/shaders/o2n_shextract.py: scan_blob searches GLSLC and BNSH magic only; scan_one supports zstd or Koei chunked zlib, NSO main, NROs, IDRK, SHN, LINKDATA and CRA. There is no BAHS or NDSR reader in this file. SARC members may be found by embedded BNSH/GLSLC signatures but no explicit recursive SARC member reader for nested compressed archives. Do not equate scanning bytes with decoding archive structures.

MKW uses Nintendo EPD sead/agl/gsys. nxnative dm/games/0400C3F00006E000/README.md: base 11558 records (726 cs,18 mesh,7261 ps,7 task,3546 vs), 40 distinct embedded main shaders; 1.8.0 11601 records, not same distribution. Archive docs/reference/shaders.md sections BNSH, BAHS, SARC and nested zstd. mkw-recomp tools/shaders/extract.py explicitly reads .sharcb BAHS, NDSR upscaler packs, BNSH, recursive SARC and zstd; base NDSR 36 stages (3 vs,3 ps,30 cs). Exact 1.8.0 NDSR usage not verified. It notes reading only first BNSH in multi-model file missed 25 observed programs. Ounce already loops over BNSH occurrences; avoid regressing that.

## Format requirements

BNSH variation count at +0x7c, table pointer +0x80, each variation 0x40, program at +0x10, six stage pointers starting +8, descriptor has control/code offsets and sizes. Check BNSH declared size, endianness, bounds and pointer arithmetic, not merely end of enclosing blob. NVN2 control magic 34127698 and version c9. Stage 5 compute, 6 task, 7 mesh, 8 ray traced at control +0x56; conventional stages use SPH bits. Graphics SPH 0x80 bytes; compute no SPH. BNSH slot may not equal stage. Preserve original control and full code incl c1.

BAHS: code region size/start at +0x18/+0x1c. Descriptor {u32 code offset,u32 zero,u32 control length,i32 relative control offset}; control +0x44 gives code length. nxnative dm/gfx/tools/shader_split.py bahs_shaders, bahs_binary_records, bahs_variations: exclude descriptor-shaped words inside controls; when binary array is validated, filter outside record slots; fallback for unrecognized arrays is explicit. .sharcfb reflection files share magic but may contain no GPU code. Preserve stage associations from valid binary/program arrays; don't pair by nearby bytes. Read SARC BOM, validate names/ranges; bounded nesting/decompression. NDSR separate format described by mkw-recomp extract.py and nxnative ndsr_shaders; only implement after confirming needed; at minimum log unsupported containers instead of silent omissions.

## Reproduced tests

Python 3.13.5, extracted original ZIP trees. Run nxnative's dm/tools/tests/test_split_bahs_entries.py: 8 passed, 0.005 s. Compare using same synthetic fixtures (set magic BAHS explicitly):
```python
import sys,tempfile,pathlib
sys.path.insert(0,'nxnative-main/dm/tools/tests')
import test_split_bahs_entries as t
sys.path.insert(0,'Ounce2NX-main/tools/shaders')
import o2n_shextract as o
for fixture in [t.bahs,t.bahs_with_payload_entry]:
    d=bytearray(fixture()); d[:4]=b'BAHS'
    ref=t.ss.bahs_shaders(d,'synthetic.sharcb')
    with tempfile.TemporaryDirectory() as p:
        f=o.Found(str(pathlib.Path(p)/'part'))
        o.scan_blob(d,'synthetic.sharcb',f); f.close()
        print(fixture.__name__,len(ref),len(f.index),dict(f.skipped))
```
Output: bahs 2 0 {}; bahs_with_payload_entry 2 0 {}. The latter's two records may be duplicate by Ounce key; compare record and unique-key counts separately after port. Both show no extraction at all in baseline. No actual MKW records examined.

## Identity / duplicates

Ounce shader_key (Python and runtime nvn.c): SHA256 first 0x48 control bytes, bytes 0x30..0x33 zero, then entire code, first 16 hex digits. Keep runtime ABI unchanged. mkw-recomp uses its own SHA1/trimmed instruction keys; compare canonical full code+control and stage, not counts/keys alone. nxnative notes base compute duplicate control has three workgroup shapes but empty EXIT; identical key need not imply identical metadata. Record divergent controls including stage, local sizes, shared memory, binding facts; do not silently treat all same-key variants as interchangeable. If live conflict needs multiple variants, version the key and pack/runtime together; no change by default. Preserve c1 bounds and SPH; require complete input stamps. No game-derived shader dumps or per-game binary fixtures in git.
