# Integration decisions (rolling, not phases)

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../final-status.md).

Reference review against fork baseline 4014307. Files inspected on fork: tools/shaders/o2n_shextract.py, src/runtime/nvn_vpool.c, nvn_dk.c, rewrite.c, loader.c, scripts/o2n_profile.py, existing runtime docs. Not a full diff or feature parity audit.

| Problem | Existing destination | Reference first | Action and acceptance |
| --- | --- | --- | --- |
| Exact dump | scripts/o2n_profile.py; games/mario-kart-world | identity.md, versions.py | Verify local module IDs and Product.180 RomFS marker before activating profile. Reject wrong build. |
| Heap and committed bytes | loader.c, commit_boot.c, reclaim.c, gate.c | nxnative game profile; mkw memory notes | Track reservation vs committed pages, pinned memory and GPU arena. Synthetic fault/reclaim check; no OOM masking. |
| Sparse terrain | nvn_vpool.c, nvn_dk.c, common/nvn_vmap.c | vk_sparse.c; nxnative sparse sections | Existing GPU sparse mappings are present; test 64 KiB aliases, mip tails, unmap fences, CPU/GPU coherence, bounded allocations. Do not rewrite entire backend. |
| Shader census | tools/shaders/o2n_shextract.py | nxnative shader_split.py; mkw extract.py | Compare record-based BAHS/BNSH discovery, stage metadata and duplicates; run malformed input fixtures and local 1.8.0 census. |
| Shader translation | existing shader tools, Ryujinx-derived decoder and uam | nxnative Ampere tests; mkw sm86 | Compare instructions and reflection; differential tests; classify missing features rather than silently drop. |
| GPU capabilities | include/o2n/nvn_abi.h, src/runtime/nvn.c | nvn2_devinfo_180.inc, nvn2.c | Audit 231.39 query values and actual required procedures; no fictional capability success. |
| Compute memory, foliage | nvn_dk.c and shader tools | mkw motionbatch, vk_mesh_cs; nxnative compute notes | Validate shared-memory use, bound scratch; keep essential compute, make optional foliage reduction evidence-based. |
| Timing | runtime/gate and present path; profile patches | nxnative frame_step; mkw logichz | Test game's real 30 mode, simulation clock and race timing; original-word checks. |
| SDK 21 services/movie | ipc.c, iface.c, s2only.c, movie.c, vdec.c | nxnative service and codec notes | Match local traces and typed results; signal only correct decoder generation; verify cup and results. |
| CPU instructions | rewrite.c, selftest.c | mkw lifter; architecture docs; SWR behavioral tests | Existing LSE/CAS paths; add only missing instruction cases with synthetic register/ordering tests. |
| Resolution/shadows | profile and existing texture caps | mkw patch catalog | Verify actual scene and RT dimensions; avoid window-only scale; shadow pool sizing follows resource changes. |

## Working target

Current blocker: user dump identity not yet checked. Start shader census early in parallel with boot investigation once local files available; don't wait for all shaders to be perfect before collecting first real failures. Candidate graphics defaults from existing upstream settings only: 704x396 or 576x324, lower if needed, texture caps and native 30 FPS. Actual availability and fidelity are unknown for MKW. A full race remains the target by Dec 13; no measured V1 results yet.

Before importing any source: verify file-specific license; record exact snapshot/hash/path, original copyright notice, modifications and tests. Do not transplant host address constants, renderer APIs or generated assets. No code changes made by this research commit.

## Newly confirmed upstream blockers

See [Ounce2NX source study](ounce2nx/README.md) and [MKW application](ounce2nx/mkw-application.md). RomFS walker rejects >32768 entries, incompatible with the reference 206202-file MKW dump. Fix with bounded metadata and synthetic large-tree tests; not just a larger constant. Mesh/task extraction and mesh draw calls are currently unsupported; audit actual required stages and implement bounded alternatives. These are static confirmed findings in matching fork blobs; runtime outcomes remain untested.
