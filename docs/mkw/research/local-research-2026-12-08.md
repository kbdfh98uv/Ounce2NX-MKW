# Key private research reference — 2026-12-08

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../final-status.md).

User-supplied archive: `investigacion-archivos-mkw.zip`.
SHA-256: `f309fac6cc5fc5a2c25b19777d51ea5e6c178fc9e7cf034b26afdaf398192cb9`.
Keep the original in private storage, outside the public checkout. The archive contains raw game segments, generated C, logs, inventories and local paths; none are copied into this repository. This sanitized index is the canonical entry point for subsequent work. The underlying report describes an older fork snapshot; it is evidence, not proof of present runtime support.

| Archive member | Use |
| --- | --- |
| report_work/REPORT.md | Identity, RomFS census, shader extraction and limitations |
| report_work/EXEFS_RE.md | CPU instruction rewrite and SDK investigation |
| report_work/decomp/STATUS.md | Incomplete C99 lift and exact-word verification |
| report_work/package/shader_statistics.json | Aggregate shader/compute statistics |
| report_work/package/census.tsv and programs.tsv | Private pairing investigation; do not publish raw tables |
| report_work/decomp/verify_stats.json | Exact-word round-trip status, not semantics |

## Findings as reported by the local investigation

- MKW 1.8.0: four expected NSO build-ID prefixes matched and 15 segment hashes verified. RomFS inventory: 206,202 files, about 21.87 GiB. These are reported local results, not re-execution here.
- Shader census: 11,565 distinct keys overall, 11,539 in stages supported by that extractor, 19 mesh and 7 task keys not supported by its baseline. 9,588 graphics program combinations were recorded as vertex+pixel; this does not establish real task/mesh/pixel pairing.
- 698 compute keys; 168 use 48 KiB shared memory. Do not reduce shared memory or skip kernels merely because of the allocation size.
- CPU report identifies 6 main CASP and 58 SDK PACGA sites not rewritten in its baseline; requires separate verification against current HEAD before modifying CPU rewrite.
- C99 exact-word round-trip reported for rtld, subsdk0, subsdk1 only. Main and sdk are unfinished. The raw-word representation does not certify semantic correctness or compilation.

## Current mesh-indirect relevance

No verified indirect argument layout or real task/mesh/pixel tuple was found in the report. The provisional count/first layout is independently referenced in supplied nxnative `dm/gfx/nvn/dmsh_abi.h` (buffer slot comment) and `hle_nvn.c` (recorded API). It is a reference, not an SDK ABI certification. Real trace of producer writes, argument address, guest barriers and shader tuple remains a prerequisite. The archive can guide further private analyses, but must not become a build dependency.

See [indirect execution](shaders/mesh-indirect-execution.md) for the implementation and gates.
