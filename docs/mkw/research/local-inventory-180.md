# Mario Kart World 1.8.0 — local analysis evidence

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../final-status.md).

Collected 2026-12-08 UTC by the owner's local analysis agent. Input: user-supplied report_work.zip, SHA-256 9d249f6af552387ba39b8415af8afa5769653c411f1401e63deb8ddce9ccb109. Extraction used fork commit 827ef06dfbd2dff9335affc8fca43a4aedd9848b, before CASP support. The user reported 662 seconds for extraction. The preliminary archive contained TSV manifests, JSON reports, logs and analysis scripts. The subsequent final MKW_180_REPORT.zip (3,305,456 bytes, SHA-256 5ba2465bcf27d3c49c2a1fbf89e894a4710737314c1d1afeaa51a06c0b78b0fd) contains eleven files, including REPORT.md. Its TSV row counts and JSON RomFS extension totals were independently recounted from the supplied archive and agree with the preliminary headline results. The identity report and original scan remain from 827ef06. This document is a sanitized synthesis, not an independent rerun on original game data. No raw manifests, personal paths, proprietary binaries or local scripts are published.

## Identity

All four reference NSO ID prefixes match. The local identity report records all 15 segment hashes verified against their respective NSO headers for all five NSOs. Build IDs are 32-byte fields, shown in full below.

| Module | Build ID | Text bytes |
| --- | --- | ---: |
| main | d00e4f399e411d0613aa8d26b1c02fef00000000000000000000000000000000 | 45820480 |
| rtld | 8f204349ed459e84bf56bbc32bd4c9c30b431aaa000000000000000000000000 | 10048 |
| sdk | 7a68b13d88183767fb9c7babffe89f3d368752e2000000000000000000000000 | 8650544 |
| subsdk0 | 746302f49f095cfca3d2188423c2bd77f9c7bd71000000000000000000000000 | 541728 |
| subsdk1 | 8dec9c0b1bed821364e77b10a07b9a287e3dab0a000000000000000000000000 | 2628112 |

The latest RomFS inventory reports ResourceSizeTable.Product.180.Nin_Ounce_NVN2.rsizetable.zs (1,325,112 bytes), resolving the earlier identity.json missing-marker entry. StaffRoll_00.webm present per identity.json. These results support matching 1.8.0 (reference numeric version 917504). The dump is stored under a directory named base, so the profile generator would infer version 0 unless the numeric version is explicitly corrected. No active profile generated in this commit. NPDM has META magic and size 1828; its capabilities have not been decoded.

## RomFS

- 206202 files, 123 subdirectories, 23483877087 bytes (21.871 GiB).
- 23 distinct filename extensions; sum of extension counts and bytes agrees with totals.
- 140974 .zs files, 17918788425 bytes; same number reported with Zstandard header magic.
- Zero scan errors reported. Largest file 487408791 bytes.
- The final raw-byte scan supersedes the inconsistent preliminary counts: SARC 164 files starting with magic, 182 files containing magic, 182 occurrences; Zstandard 140974 / 184431 / 185041; BAHS 1 / 5 / 11; NDSR 0 / 5 / 5; BNSH and BFSHA 0 / 0 / 0. These are raw signature matches in stored bytes, not validated container counts or counts after decompression. The extractor independently reports one skipped NDSR container, but the final log does not identify its source path. The final scan took 1588.8 seconds. No further full raw-byte scan is needed for shader work.
- Minor transcription error in REPORT.md: .xtx total is 3,851,384 bytes in the JSON, not 385,138. The JSON sums exactly to 23,483,877,087 bytes.

## Shader extraction

Recounted the supplied census.tsv, shaders.tsv and programs.tsv directly. Counts below agree with shader_statistics.json and summary.txt. All nine test_agl.py tests passed in the supplied test log (0.504 s).

| Stage | Discovered records | Stage/key/control variants | Unique keys |
| --- | ---: | ---: | ---: |
| Vertex | 14433 | 3543 | 3543 |
| Pixel | 14463 | 7299 | 7298 |
| Compute | 1165 | 700 | 698 |
| Mesh | 30 | 19 | 19 |
| Task | 24 | 7 | 7 |
| Total | 30115 | 11568 | 11565 |

- 11539 unique conventional keys in shaders.tsv; 9588 unique VS+PS program pairings in programs.tsv.
- 18547 records beyond distinct stage/key/control variants; two keys have multiple controls (three excess variants). Inspect those locally before assuming one runtime key is always sufficient.
- First-source labels of the conventional keys: 6552 BNSH, 4987 BAHS. The 4987 BAHS keys demonstrate the importance of the new parser; this is attribution by first source, not a controlled old-vs-new full dump comparison.
- Summary reports 30 mesh and 24 task records skipped for translation, and exactly one NDSR container without reader. No other skip categories reported; this does not prove all compressed assets were parsed.
- Reference external count 11601. Difference from all-stage unique keys = 36; difference from supported keys = 62. The referenced NDSR catalog has 36 programs (30 CS, 3 VS, 3 PS), a strong hypothesis for the gap, not a verified key-for-key reconciliation. Add NDSR parser and retest its container; compare normalized stage/key/control sets. 11565/11601 = 99.69% numerical ratio, not measured extraction recall or Maxwell compilation success.
- 698 compute keys: 477 have zero shared memory, 53 have nonzero shared memory below 48 KiB (maximum in that group 8192 bytes), 168 exactly 49152 bytes, none larger. Metadata parsed from selected controls; no DKSH compiled or GPU executed. 48 KiB native path still requires hardware test.

## CPU compatibility

Local Python scanner port of the pre-CASP rewrite.c classified 14412728 aligned text words across five modules. It reports:

| Module | Unsupported matches | First word | Text offset |
| --- | ---: | --- | --- |
| main | 6 CASP | 48627c22 | 0x3da124 |
| sdk | 58 PACGA | 9ad13262 | 0xaeef4 |
| rtld | 0 | — | — |
| subsdk0 | 0 | — | — |
| subsdk1 | 0 | — | — |

The local first CASP differs from the upstream issue's first word/offset; do not assume the issue was 1.8.0. Current fork implements all eight valid CASP forms; actual latest classifier has not been run over these text segments. PACGA remains rejected by current rewrite.c and is the next concrete candidate boot blocker. Investigate semantic use and code-vs-data before deciding a safe lowering. Do not replace PACGA with NOP or an arbitrary value. The Python prefilter is incomplete: it excludes 0x99 top byte allowed by the LDAPUR/STLUR mask. Verified by enumerating high-byte possibilities for each mask in the supplied Python script. Therefore zero counts in other modules and total 64 are not definitive. Re-run the actual current C classifier on all aligned text words, with appropriate scale_ticks setting, no high-byte filter. Report all unsupported word/offset pairs and module IDs; actual executable segments may contain embedded data. No original code windows need to be published.

## Immediate next work

1. Obtain a current C classifier scan; inspect PACGA context and select a semantics-preserving solution.
2. Implement/test NDSR reader using reference parsers and the verified local container; reconcile actual inventories.
3. Generate and review a version-locked local profile with correct numeric version and module IDs, then build conventional shaders with the existing toolchain. Keep game-derived assets private.
4. Cross-build runtime and exercise self-tests, packed RomFS, heap/GPU residency and actual boot. No hardware success or performance is established by this report.

The final report does not add a current C classifier run, all PACGA offsets, instruction-use contexts, the exact skipped NDSR path, or compiler/hardware tests. Its ARM64 results still derive from the pre-CASP Python port; the earlier prefilter warning therefore remains applicable. No repeat extraction or full RomFS raw-magic scan needed just to produce this report. Source evidence remains local/private.

## Follow-up: actual C scan after PACGA implementation

The five supplied NSOs have now been directly inspected, their text hashes verified, and every aligned text word scanned with the current C rewriter. The former Python prefilter is no longer needed for these results. Baseline after CASP rejected 58 PACGA in sdk only; updated host scan/apply passed 5/5 modules, zero recognized unsupported words. See [PACGA evidence](pacga.md) for exact scope and limitations. The older CPU table above is historical, not the current rejection count.

## Follow-up: NDSR reader

The [NDSR integration](shaders/NDSR-implementation.md) is implemented and tested with synthetic data and reference parser comparisons. The preceding inventory totals remain the last measured full-dump counts. Actual NDSR extraction, unique key reconciliation and compilation pending; do not add the hypothesized 36 to measured totals yet.
