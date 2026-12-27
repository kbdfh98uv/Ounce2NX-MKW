# BAHS extraction and shader census — implementation

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../../final-status.md).

Implementation: [3c3fdbf](https://github.com/kbdfh98uv/Ounce2NX-MK/commit/3c3fdbf6516e0f53f4e318162bb057af17709164).

## Changes

- tools/shaders/o2n_agl.py adapts nxnative MIT BAHS descriptor selection, validated binary-array filtering and variation pairing; preserves attribution in the source and existing LICENSE-nxnative.txt. Source archive SHA256 430a0c5633b4a34286b64b3f3983f9bd50efed8a44cdcdb61eb4fea9a0caf6f3, dm/gfx/tools/shader_split.py functions bahs_shaders, bahs_binary_records, bahs_variations. Synthetic tests adapt dm/tools/tests/test_split_bahs_entries.py. The implementation only handles NVN2, unlike the upstream multi-generation reader.
- Reject malformed code region, bound control/code slices, filter descriptors inside the 0x48-byte control header, validate binary record sizes/counts before treating slots as authoritative. If the array layout cannot be validated, retain scan candidates with a diagnostic; these are not all guaranteed correct. Pair vertex/pixel only from validated program records and matching stages. Reflection-only archives are reported, not treated as binary shader data.
- SARC members parsed with either BOM, validated table/member/name bounds and recursion limited to eight nested levels. Nested zstd is attempted using existing decompressor; if absent a diagnostic is emitted. Depth limit is not a decompressed-byte budget. No new dictionary support.
- BNSH optional NVN2 RT/task/mesh pointers are recognized only when the control stage byte matches and descriptor bounds fit. Unsupported stages are recorded, not queued for translation. Existing BNSH/GLSLC scan and runtime key ABI retained.
- census.tsv aggregates discovered records by stage, runtime key, normalized full control SHA256, occurrence count and one representative source. Distinct controls sharing a runtime key remain visible. translation_supported means stage accepted by the current pipeline, **not** successful compilation or rendering. shaders.tsv still contains conventional stages only; programs.tsv holds supported graphics pairings. Record counts, unique keys and control variants are different metrics. Not a complete reference census yet: NDSR is explicitly logged as unimplemented; other formats, malformed archives, dictionary-compressed data and dynamically loaded modules may affect coverage.
- Optional --expect-main rejects wrong NSO Build ID before scanning, and missing RomFS is rejected. Does not establish RomFS identity or check all modules. Keep the original extracted dump locally. No modifications to Ryujinx emitters, uam, DKSH pack ABI or console runtime. No mkw-recomp source imported yet; its independent decoder remains an oracle for demonstrated failures.

## Reproduce locally

```sh
python3 tests/shaders/test_agl.py
```

Linux Python host: 9 unittest methods passed in 2.373 s. Includes BAHS control false descriptor, validated record stray, malformed array fallback, reflection/truncation, both SARC byte orders + nesting, unsupported stages with same runtime key, BNSH optional task/mesh slots and conventional vertex stage, program pairing, actual CLI multiprocessing census and expected-main rejection. Two distinct synthetic BAHS records are extracted (baseline 0); second fixture has 2 records but 1 unique key, not a missing shader. CLI fixture produces four records and two supported unique keys. Git tree verified exact tested blob hashes: extractor 09ce45d631c23b9745204bf589ad8cd845e4935d, agl cba109d739903b0fcdaa555800cb48772d8d6fd5, tests b88a47cea3fb1a12ddcb4bde14d59463a264eb49. No real zstd decompression tested in this environment, no compiler or hardware run.

## MKW 1.8.0 local inventory

After verifying matching ExeFS and RomFS (see ../identity.md; Product.180 marker is supplementary evidence), use the repository shader-tools environment and the known reference main prefix:

```sh
external/shader-venv/bin/python3 -I tools/shaders/o2n_shextract.py \
  -j 2 --expect-main d00e4f399e411d0613aa8d26b1c02fef \
  <dump>/updates/917504/exefs <dump>/updates/917504/romfs private/mkw-shaders
```

Use an actual fresh output directory, not one holding unrelated files. Reference 11,601 is not an unconditional expected number: reconcile stage/record/unique counts, duplicates and all skipped diagnostics, using the actual dump and nxnative/mkw-recomp manifests. Inspect census.tsv and summary.txt before running o2n_shbuild.py. Do not publish game-derived parts or shader binaries. Share sanitized aggregate counts and failure categories; actual shader correctness requires compiler results and GPU execution.

## Next useful work

Run local inventory on matching 1.8.0. If NDSR appears, implement and test its record parser from the references; reconcile all known sources. Then compile supported stages via the existing tools, classify actual failures and compare against nxnative and mkw-recomp. No claim that 11,601 shaders have been extracted or translated. No actual dump or devkitPro/compiler in this environment.
