# Meshlet Native Compatibility — bounded compute foundation

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../../final-status.md).

User approved A + B + C: offline lowering to compute plus indexed graphics, stable GPU compaction, bounded batching. This commit series is a foundation, not a functional mesh renderer. No NVN hooks, pack ABI, translator, build integration or conventional shader code changed.

## Evidence and source

Local census records 19 mesh keys (30 records) and 7 task keys (24 records); all 26 first-source labels point to DrivePassShaderDefault.sharcb within Shader/Drive.Nin_Ounce_NVN2.release.sarc.zs. No actual shader bytes from this archive were supplied. The older census does not establish pairing, workgroup bounds, required draws or use frequency. nxnative dm/gfx/tools/dmsh_meshstage.py documents raw control fields; mkw-recomp runtime/shaders/mesh/mesh_compact.comp and runtime/gfx/vk/exec/vk_mesh_cs.c motivate the compacted compute architecture. The new planner and GLSL are independent implementations with a different bounded contract, not the Vulkan backend copied.

## Implemented and tested

- [Planner/compaction commit da33d50](https://github.com/kbdfh98uv/Ounce2NX-MKW/commit/da33d5065b33ba3311b92ab2c4a7a7df82b6faac): include/o2n/mesh_plan.h and src/common/mesh_plan.c (portable C99). Checked 256-byte-aligned slices for payloads, counts, group map, vertices, primitive attributes, 32-bit indices and arguments. Largest feasible batch within a caller-supplied cap <=32 MiB, maximum 256 task groups and provisional 32 children per task. Bounds are design choices, NOT measured limits of MKW. No allocation or GPU fence handling yet. Zero task count supported. Single batch too large returns failure; no geometry truncation.
- CPU oracle: stable (global task ID, child ID) map; validates all counts and capacity before writing. GPU GLSL prototype src/runtime/shaders/mesh_compact.comp emits indirect dispatch xyz and valid group count/error; uses a dummy group for zero/error and requires the future mesh consumer to guard BOTH fields. One invocation, provisional 256-task cap. No indexed draw arguments until the actual mesh-output finalizer exists. Caller must dispatch exactly one group and establish resource bounds, barriers and fences. No GPU compilation or execution was performed.
- Targeted capture tools/shaders/o2n_mesh_extract.py delegates BAHS/SARC/Zstd and key generation to existing extractor. Preserves exact controls and code in a separate private directory, raw variants and source occurrences, metadata errors, raw topology and primitive SPH range diagnostic. Does not alter conventional manifests. Does not establish task/mesh/pixel program pairs. No full RomFS scan required.

## Validation

`python3 tests/shaders/test_mesh_plan.py`: 4/4 methods, 0.814 s, real C compiled with cc -std=c99 -Wall -Wextra -Werror -O2; 10,000 randomized planner layouts checked against independent Python arithmetic and 10,000 randomized stable compactions checked against list expansion; coverage of 2,000 tasks across batches; zero, overflow, invalid capacity and budget tests. These are CPU tests, not GPU measurements.

`python3 tests/shaders/test_mesh_extract.py`: 3/3 methods, 0.003 s. Metadata, variant preservation, exact bytes and nested wrapper adapter tested; wrapper parser is a test double. Real BAHS/SARC/Zstd end-to-end capture not tested here. No dotnet, uam or glslangValidator installed; no DKSH produced. Source build integration remains pending. Tests do not certify arena reuse across queues or memory barriers.

## Next work, in order

Run the targeted capture on the actual private Drive archive using:

```
python3 -I tools/shaders/o2n_mesh_extract.py "PATH_TO_DRIVE_ARCHIVE" "private/mesh-capture"
```

Use shader-venv Python for Zstandard when needed. Output must stay outside public version control; share only mesh_inventory.json if needed. Check stage/key set against census, and inspect program ranges/actual NVN shader binding evidence before inferring pairs. Decode output attributes and ISBE layout; preserve per-primitive semantics, task payload, c0 resource offsets and logical stages. Implement actual offline lowering, metadata and shader pack variant ABI, mesh-output index finalization, vertex adapter, commands and bindings, and bounded GPU arena ownership/barriers. Validate generated geometry and indirect args with synthetic shaders; exercise actual draws on Switch. The 8/16/32 MiB target is per arena, not a global GPU memory guarantee; account for all in-flight allocations before enabling any runtime path. No draw stubs were enabled or replaced by this foundation.

## ISBE and Deko3D follow-up

[ISBE layout and backend evidence](mesh-isbe-and-backend.md): validated stage memory layout, CPU output oracle, isolated body translation path, and indirect synchronization requirements from the supplied Deko3D/Drako3D archives. No executable mesh wrapper or draw path yet.

## Compute wrappers follow-up

[Task/mesh wrappers](mesh-compute-wrappers.md): actual synthetic task → compact → indirect mesh compute execution passed in host OpenGL; output contract and planner extended for per-meshlet counts. Finalization, real shader translation and NVN/Deko3D runtime still pending.

## Geometry finalization

[Geometry output finalizer](mesh-finalizer.md): stable live-index compaction, indirect draw arguments, bounded scratch and synthetic GL pipeline tests. Vertex adapter, real shader linkage and Deko3D execution remain pending.

## Native Mesh Vertex Adapter

[Vertex-pulling adapter](mesh-vertex-adapter.md): explicit fragment linkage, direct and per-primitive paths, and complete synthetic indirect rasterization on host GL. Actual MKW program pairing, DKSH pack and NVN/Deko3D runtime remain pending.

## Native Mesh Resource Binding

[Resource binding](mesh-resource-binding.md): strict offline logical-stage plans, portable C resolution, dirty masks, synthetic compute and NVN replay capture source. Actual reflection, push/deferred state, physical binding and mesh pack/queue integration remain pending.

[Resource binding completion follow-up](mesh-binding-completion.md): bounded deferred handle snapshots, raw push capture and physical emission adapter; 42 host tests. Actual shader binding ABI and mesh execution integration pending.

## Native Mesh Shader Pack

[Independent mesh shader pack](mesh-shader-pack.md): deduplicated offline pack builder, exact original-key lookup, lazy verified C reader, bounded metadata and 46 host tests. Real UAM outputs, program pair evidence and console executor integration pending.

## Native Mesh Command Execution

[Deko3D command encoder](mesh-command-execution.md): lazy DKSH residency, bounded task/direct mesh dispatch, shared physical binding cache, ordered finalization and indexed indirect draw. 50 host tests; actual allocator, fences and NVN replay integration pending.

## Native Mesh GPU Arena

[Global fenced GPU arena](mesh-gpu-arena.md): bounded shared geometry, immutable constant pages, permanent guest c1, lazy DKSH code blocks, actual encoder integration with a mock driver; 52 host tests. NVN service lifecycle, real shader pack and console execution remain pending.

## Native Mesh NVN2 Integration

[Diagnostic replay and service bridge](mesh-nvn-integration.md): private pack discovery, exact program selection, 1D typed records, conditional queue lifetime hooks. 11 targeted host tests; actual rendering disabled pending ABI, resource state, real pack and console validation.

## Native Mesh Resource State Integration

[Revisioned resource state and lease-scoped uploads](mesh-resource-state.md): independent C0/C2/push revisions, bank demand from resident reflection, no repeated constant uploads on unchanged state inside a lease. Targeted host test and sanitizers passed. Full NVN2 ABI, state restoration, private pack and hardware validation remain open.

## Native Mesh State Restoration

[Queue-local physical clobbers and lazy restoration](mesh-state-restoration.md): 12 bytes per queue, selective shader/SSBO invalidation, restart suppression for consecutive mesh draws, no new barriers or CPU waits. Two targeted host executables passed, full integration and hardware not certified.

## Native Mesh Synchronization Optimization

[Maxwell dependency edges and retired arena acquisition](mesh-synchronization.md). Default barriers retained; experimental entry downgrade requires all earlier leases retired and independently ordered guest hazards. Same-queue fence queries stop at the first available page. Host policy/arena test passed; hardware not certified.

## Native Mesh Indirect Execution

[Bounded GPU indirect preparation](mesh-indirect-execution.md): optional v2 private pack, count/first validation, dynamic parameter blocks and protected indirect dispatch. Real NVN replay remains diagnostic-only. [Key private research index](../local-research-2026-12-08.md).

## Native Mesh Hardware Certification

[Independent synthetic Switch V1 NRO](mesh-hardware-certification.md) exercises the actual encoder/session using a generated non-game pack and verifies GPU output after fences. Portable verifier passed; cross-build and physical hardware execution not yet verified. Real NVN replay remains disabled.
