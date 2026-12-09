# Native Mesh — Real MKW Shader Pack

**Status: original Drive archive received and inspected; candidate grouping confirmed against all 26 known task/mesh keys. Actual body translation and diagnostic UAM compilation passed; pack review pending. No real-game pack or runtime authorization yet.**

## Exact current blocker

Reopened the owner-supplied research ZIP (fingerprint in [private research index](../local-research-2026-12-08.md)). Its census contains 19 mesh and 7 task keys (54 descriptor occurrences), all first seen in `Shader/Drive.Nin_Ounce_NVN2.release.sarc.zs`, member `DrivePassShaderDefault.sharcb`. The archive contains the conventional program table, census, research notes and decompressed CPU NSO segments, but not that original RomFS archive, mesh bodies, or original full main NSO file. The first-seen source does not prove that other occurrences are absent elsewhere. These counts are the baseline, not a claim of complete extraction. The owner subsequently supplied that archive. An independent local inspection decompressed 798,820 bytes to 6,385,692 bytes, found seven SARC members, and validated the target binary table (2,580 descriptors, one stray scan candidate rejected, zero missing records) and 90 program ranges. All 26 task/mesh keys matched the previous census, with 30 mesh and 24 task occurrences. Five program ranges contain exact repeated kind/stage patterns: mask 0x32 uses pixel/task/mesh and mask 0x22 pixel/mesh. These produce 30 candidate occurrences (22 distinct tuples, 16 distinct pixel keys), no raw-variant ambiguity for selected keys. Actual runtime linkage remains unproven. The independently identified original main NSO has also been received and verified.

## Pipeline

The ordinary extractor and conventional pack ABI remain unchanged. The BAHS parser optionally retains validated variation record ranges and their original offsets/kind values, including records with no validated descriptor. The new targeted tool stores all mesh/task raw variants and candidate pixel stages separately. It never zips stages across groups or guesses pairings by filename, ordering, or co-occurrence in a container. The observed mask/kind/control-stage pattern must agree across the entire program range before splitting it into repeated candidate variations. Each candidate must have consistent task/payload metadata. Unknown, malformed, reordered or incomplete ranges produce no candidates; no guessing around missing records. Exact duplicate raw tuples are deduplicated in the review template, retaining occurrence IDs. These remain candidates for review, not proof of program linkage. Duplicate or incomplete variations and mesh records without a valid group remain visible as blockers. Original pixel key and full raw identity are preserved. Unverified fallback descriptor arrays never produce candidates.

Translation reuses the existing Ampere-to-GLSL translator: isolated mesh-body jobs, ordinary pixel SPH and stage bank 29, exact instruction and constant spans, original raw keys and reflection; output hash per artifact. Existing ISBE wrapper and resource binding tools are reused. Failed jobs and blocked layouts are kept for diagnosis. No body-only output may be treated as executable.

The review template is intentionally not approved. Every selected program needs explicit evidence of original pairing, location/generic mapping and interpolation, plus a reviewed upper bound on task child count. A direct mesh requires child limit 1. The pack builder checks the reviewed capture/translation identities, exact shader artifact hashes, original pixel capture, wrapper/binding artifacts, and original main ID. It recompiles each selected pixel from the same translated GLSL with UAM, uses the ordinary entry writer, rejects dropped/bindless resources, and compares the exact resulting entry with the runtime's conventional pack/fix precedence if supplied. Otherwise it emits an isolated pixel-only conventional pack for testing, not a replacement for a complete game pack. Output is atomic and private. Existing mesh pack module/source deduplication, 256 MiB disk cap, 256 module/512 tuple cap, scratch checks and runtime lazy loading are preserved. No changes to the renderer's hot path or arena. A pack is not an activation receipt.

## Private local commands

Build the tools on Linux with the .NET 10 SDK and existing dependencies:

```sh
./scripts/build-shader-tools.sh
P=external/shader-venv/bin/python3
"$P" -I tools/shaders/o2n_mesh_real.py prepare \
    /path/to/Drive.Nin_Ounce_NVN2.release.sarc.zs private/mkw-mesh-capture
"$P" -I tools/shaders/o2n_mesh_real.py translate \
    private/mkw-mesh-capture private/mkw-mesh-translation \
    --xlate external/xlate/o2n_xlate.dll
"$P" -I tools/host/o2n_mesh_real_pack.py review-template \
    private/mkw-mesh-capture private/mkw-mesh-translation private/mkw-mesh-review.json
```

Compare the new inventory against the 26-key baseline and inspect `pairing.json`, `body_report.json`, translation logs/reflection and `wrapper_report.json`. For each candidate, review actual original linkage (including SPH and varying components) and resource ABI, choose the proven child bound, provide link schema 1 as documented in [vertex adapter](mesh-vertex-adapter.md), and set reviewed=true only after that investigation. If the archive exposes no unambiguous candidates, obtain real runtime program binding traces instead of inventing a pairing.

```sh
"$P" -I tools/host/o2n_mesh_real_pack.py build \
    private/mkw-mesh-capture private/mkw-mesh-translation private/mkw-mesh-review.json \
    --main-nso /path/to/exefs/main --main-build-id FULL_VERIFIED_64_HEX_ID \
    --uam external/bin/o2n-uam --conventional-pack /path/to/shaders.pack \
    --out private/mkw-mesh-pack
```

If the existing conventional pixel entry does not match exact reviewed source/compiler output, stop and reconcile compiler flags, reflection and provenance; do not overwrite it automatically. Omit --conventional-pack only for an isolated private subset experiment. Inspect `real-pack-evidence.json` and `mesh-pack.json`. Never publish private files. Runtime activation is a separate explicit decision after review and physical mixed-replay testing; see [activation](mesh-runtime-activation.md).

## Tests and next gate

New tests exercise real BAHS parsing with synthetic variations, missing/ambiguous groups, direct/task agreement, pixel body spans, tampered capture and no-output-on-failure; reviewed pack generation uses synthetic fixture translation and structural mock UAM, including exact pixel entry comparison. CI also runs the original BAHS/NDSR and mesh regressions, actual UAM synthetic certification build, and .NET translator build/selftests. CI results must be checked separately; these tests do not contain original game shaders. Direct GitHub cloning remains unavailable; the verified public compiler artifact now runs locally. Obtain the original archive, run capture and actual body translation, inspect concrete failures, then build and validate real selected tuples. Do not claim a complete real pack until original data are processed.

Local independent layout inspection of the actual payload: task groups 32 threads, mesh groups 8 or 32 threads; task stage memory 272–1,424 bytes, mesh stage memory 2,420–23,124 bytes (before alignment and translator overhead). No known ordinary LDS/STS opcode or incomplete position output found in the 26 keys by the existing provisional checks. This is not a compiler result or a guarantee of support. No proprietary bytes sent to hosted CI.

## Original main identity and SPH preflight

The owner supplied the complete main NSO: 33,675,223 bytes, exact 32-byte expected main build identity, three embedded SHA-256 segment digests verified after LZ4 decompression; all three segments match the previous private research byte-for-byte. The real-pack builder now requires all three segment hashes and bounded nonoverlapping segment spans, and includes the verification receipt privately. No original binary or digest list is published. Independent SPH audit of all 22 distinct candidate tuples found all declared generic components present, uniform interpolation within each used generic, and 12 tuples consuming per-primitive data. The new preflight reads original SPH input modes and mesh output fields; the reviewed link must match those lanes and interpolation exactly. Wider or differently mapped translated declarations remain blocked pending review rather than silently substituting zero. This is static linkage evidence, not runtime proof. See the actual private compiler results below.

## Private compilation results and sparse IMAP lanes

Portable compiler artifact from commit 565c384 (run 48220321374) downloaded to the private environment, SHA256SUMS verified, translator selftests passed. Independent extracted job list: 26/26 Task/Mesh and 16/16 Pixel original bodies translated, zero translator notes. Actual UAM: all 16 Pixel DKSH and all 26 isolated compute bodies compiled; an independent local reproduction of the wrapper contract also compiled 26/26 wrapped compute modules (198,912 bytes; max reported shared 23,296 bytes, scratch 2,048 bytes/warp, GPRs 73). This is compile evidence, not the production pack pipeline or GPU execution evidence. Five of six direct tuples use no textures/images; the sixth has two pixel textures. Direct fragment declarations are vec4 even when original SPH enables only a subset of lanes, including a y-only generic. The strict adapter formerly blocked them. Schema 1 now optionally accepts explicit SPH components and requires every translated sparse vector read to be a literal swizzle within those active lanes. It rejects whole-vector/dynamic accesses and macro ambiguity; inactive lanes alone may be zero-filled, without storing them in the arena. Real-pack review template proposes a linkage only when the source proof succeeds; it never marks a tuple reviewed. Next: run the exact production wrapper/binding/adapter/pack tools on the private capture, review task child limits and runtime resource ABI, compare exact conventional pixel entry, and certify actual replay. No real-game pack or receipt issued yet.
