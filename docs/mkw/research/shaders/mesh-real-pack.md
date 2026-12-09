# Native Mesh — Real MKW Shader Pack

**Status: targeted private capture, translation and reviewed pack pipeline implemented; original MKW shader payload unavailable in the supplied research archive. No real-game pack or runtime authorization yet.**

## Exact current blocker

Reopened the owner-supplied research ZIP (fingerprint in [private research index](../local-research-2026-12-08.md)). Its census contains 19 mesh and 7 task keys (54 descriptor occurrences), all first seen in `Shader/Drive.Nin_Ounce_NVN2.release.sarc.zs`, member `DrivePassShaderDefault.sharcb`. The archive contains the conventional program table, census, research notes and decompressed CPU NSO segments, but not that original RomFS archive, mesh bodies, or original full main NSO file. The first-seen source does not prove that other occurrences are absent elsewhere. These counts are the baseline, not a claim of complete extraction. Obtain the one original archive from the verified local 1.8.0 dump. For pack construction the original independently identified main NSO is required too; no need to copy the entire RomFS.

## Pipeline

The ordinary extractor and conventional pack ABI remain unchanged. The BAHS parser optionally retains validated variation record ranges and their original offsets/kind values, including records with no validated descriptor. The new targeted tool stores all mesh/task raw variants and candidate pixel stages separately. It never zips stages across groups or guesses pairings by filename, ordering, or co-occurrence in a container. A group with exactly one mesh and one pixel, at most one task, no missing/extra stages and consistent task/payload metadata becomes a **candidate** for review, not proof of program linkage. Duplicate or incomplete variations and mesh records without a valid group remain visible as blockers. Original pixel key and full raw identity are preserved. Unverified fallback descriptor arrays never produce candidates.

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

New tests exercise real BAHS parsing with synthetic variations, missing/ambiguous groups, direct/task agreement, pixel body spans, tampered capture and no-output-on-failure; reviewed pack generation uses synthetic fixture translation and structural mock UAM, including exact pixel entry comparison. CI also runs the original BAHS/NDSR and mesh regressions, actual UAM synthetic certification build, and .NET translator build/selftests. CI results must be checked separately; these tests do not contain original game shaders. The local environment cannot clone GitHub or run .NET/UAM. Obtain the original archive, run capture and actual body translation, inspect concrete failures, then build and validate real selected tuples. Do not claim a complete real pack until original data are processed.
