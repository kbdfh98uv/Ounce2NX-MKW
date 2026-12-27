# Native Mesh Command Execution

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../../final-status.md).

Implementation: [83d0a61](https://github.com/kbdfh98uv/Ounce2NX-MKW/commit/83d0a610d516a780a309f1837164c57cc9b5ae2c). New isolated service-thread command encoder in src/runtime/nvn_mesh_exec.c and include/o2n/mesh_exec.h, built against the supplied Deko3D public header. This is not an enabled NVN replay path: the actual GPU memory providers, fences, original fragment state and draw hooks remain to be integrated.

## Module residency

A caller-owned array indexed by the immutable mesh pack module ID retains initialized DkShader objects, binding plans and original c1 extents. A cold miss uses the existing verified pack reader, copies only DKSH code into a caller-provided Deko3D code block and calls dkShaderInitialize with the separate control header, following the original Ounce2NX code_alloc pattern. Checks code alignment, block bounds including DK_SHADER_CODE_UNUSABLE_SIZE, shader validity and physical stage. The original guest c1 is separately uploaded, not confused with compiler constbuf1. Publish a resident slot only after successful initialization. Warm hits do not read or hash the pack, allocate code, copy code or initialize shaders. No eviction or automatic allocation: providers own reservations, coherence and retirement. Use one staging buffer sized to the largest needed bundle. Failed allocations may consume provider capacity. Do not retry indefinitely.

The conventional fragment shader is reused by exact original key and external-entry digest. o2n_me_pixel validates the conventional entry's DKSH stage and scratch requirement. Caller must ensure the actual DkShader was created from that exact entry, without shader swaps or depth patches. Hash once at cache time; never per draw. Actual compiler provenance and fragment linkage still need evidence.

## Batch recording and bounds

o2n_me_batch records one maximal safe 1D batch using o2n_mesh_plan. Returns the exact number of task groups consumed; caller must not ignore remaining groups, and must establish that splitting preserves guest semantics. Zero work emits no GPU commands. Checks task ID overflow, arena alignment/span/cap, program identity, selected modules' scratch needs and required auxiliary plan operands. Resolve both task and mesh bindings before issuing dispatches. One 512-byte immutable parameter upload contains two 256-byte-aligned uniform blocks (16-byte wrapper/compact and 32-byte finalizer payloads); no GPU count readback and no per-pass CPU parameter overwrite. No heap allocation by the encoder itself. Provider must use Code|CpuUncached or equivalent coherent memory for code and keep constants, parameter blocks and all other extents alive until retirement.

The caller supplies original logical task/mesh resource snapshots, correctly constructed driver and push banks, original fragment resources and fixed graphics state. It must prevent guest extents aliasing private scratch, restore conventional graphics/compute state, invalidate the mesh cache when other commands change ownership and handle driver errors. These requirements are not yet implemented in the NVN service.

## Command order and barriers

Based on the supplied deko3d-master source (source/dk_shader.cpp, source/cmd_bind_common.cpp, source/maxwell/gpu_base.cpp) and existing Ounce2NX runtime code allocator and shader loader:

| Transition | Barrier |
| --- | --- |
| Enter batch / reuse scratch | Full |
| Task -> compact | Primitives |
| Compact -> indirect mesh | Full |
| Mesh -> prefix | Primitives |
| Prefix -> scatter | Primitives |
| Scatter -> indirect indexed draw | Full |

Each barrier currently invalidates shader and L2 caches. Deko3D documents Primitives as completing earlier primitives and compute; Full also disables subsequent command prefetch. Full is essential before GPU-generated indirect arguments are fetched. Scatter reuses the dispatch xyz from compact, which was already ordered by Full; prefix changes only draw arguments and metadata, not dispatch xyz. These are conservative source-derived ordering choices, not a proof of minimum barriers or cache visibility on real Maxwell. Retain the entry Full when reusing one arena in the same stream. Across queues use explicit fences, not this barrier alone. Actual hardware zero-count indirect drawing and cache visibility remain untested.

Task path: five compute dispatches (task, compact, mesh indirect, prefix, scatter indirect), one indexed indirect draw, six barriers. Direct path omits task and compact, uses direct mesh/scatter dispatches and four barriers. Both use the same physical binding cache throughout; helper bindings are diffed rather than unconditionally reset. Draw arguments at arena args +32; dispatch arguments at args +0. Bind generated VS plus original PS with graphics mask; bind 1 vertex SSBO for vertex-only or 3 for corner/primitive mode, Uint32 compact index buffer and Lines/Triangles topology. No CPU waits, no readback and no new expanded geometry allocation. No point-size support. Driver APIs return void; recording success is not GPU success.

## Verification

Executed O2N_DEKO_INCLUDE=/tmp/deko-mb-include python -m unittest discover -s tests/shaders -p 'test_mesh_*.py' -q: 50/50 tests passed, 27.588 s, no skips. The four new methods compiled actual C99 encoder, pack reader, planner, codec, binding resolver and physical emitter with cc -std=c99 -Wall -Wextra -Werror -O2 and real Deko3D header, linked to a mock driver. Verified command order, direct and task paths, index/argument offsets, selected shaders, UBO/SSBO extents and original c1, primitive and vertex-only output modes, exact parameter contents, bounded partial batch counts, warm residency (six initial modules, zero reload on repeated batch), wrong pixel identity, insufficient queue scratch, insufficient arena, overflowing logical IDs, zero work, corrupted module, mock driver init and upload failure. Earlier GL synthetic rasterization and binding tests reran with llvmpipe. All four published blobs matched tested local versions. No real DKSH/UAM or actual Deko3D driver execution, no console cross-build or FPS measurements.

## Next integration gates

Implement Native Mesh GPU Arena: a real bounded Deko3D memory provider using existing code allocator where possible, immutable per-batch parameter/driver-constant ring with fence retirement, bounded module staging and explicit lifetime accounting across queues. Then wire pack discovery, exact conventional pixel provenance, fixed graphics state and mesh command replay, with ownership invalidation/restoration and fault rejection. Resolve actual shader binding/push/deferred ABI and original program pairs, compile real shaders with patched UAM, cross-build devkitPro, and validate hardware barriers and performance. The eight original mesh draw stubs remain unchanged. No mesh support advertised.
