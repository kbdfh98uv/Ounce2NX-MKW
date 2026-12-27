# Meshlet Native Compatibility: ISBE layout and backend evidence

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../../final-status.md).

Code: [240507d](https://github.com/kbdfh98uv/Ounce2NX-MKW/commit/240507dc7ef12e185cf80f3d9155b30c20d8fcef). This is the next component of A+B+C, not a functioning mesh renderer. Existing NVN mesh draw stubs and pack ABI remain unchanged.

## Supplied library snapshots

Both archives were inspected directly. No driver code or binaries were imported.

| Snapshot | Entries (including directories) | SHA-256 | License |
|---|---:|---|---|
| deko3d-master.zip | 79 | 11fffcd238bd3b849d73805b2856f03e1af631f1941ab2ea1377e3f85c9cb88f | zlib, fincs 2018-2020 |
| drako3d-master.zip | 119 | 7d1a28958235068d9be78952471da61f19ac5cc8764c39cc7755d3ae1002689a | zlib, fincs 2018-2020 and PalindromicBreadLoaf 2026 |

Drako3D README identifies the GA10F/T239 Switch 2 target, with a separate GM20B build option (GPU_ARCH=maxwell), and recommends deko3d for Switch 1-only work. Its supplied public drako3d.h and implementation do not expose mesh/task stages or mesh-draw APIs. Its working-feature list describes conventional graphics and compute. Do not mistake that snapshot for an implementation of the missing NVN2 mesh pipeline. Keep the fork's pinned deko3d and patches; this study of a master snapshot is not a proposal to replace or upgrade the dependency.

### Maxwell execution contract

From deko3d include/deko3d.h, source/queue_compute.cpp, source/maxwell/gpu_compute.cpp, gpu_3d_base.cpp and gpu_base.cpp:
- DkDispatchIndirectData is three u32 words (x,y,z); DkDrawIndexedIndirectData is five words (indexCount, instanceCount, firstIndex, signed vertexOffset, firstInstance), 4-byte address alignment. Both shapes are also in drako3d.h. The Maxwell compute path copies the indirect dimensions into its QMD (y/z 16-bit) and driver constants via raw GPU command data; indexed draw uses five raw GPU words.
- DkBarrier_Full is specifically required for ordering GPU-produced indirect argument reads: the implementation disables command list prefetch, unlike a mere primitive barrier. First implementation should use Full plus appropriate shader/global-data and L2 invalidation on producer-to-indirect-consumer transitions; verify cache correctness on hardware before weakening. Order task writes -> compact -> indirect mesh dispatch -> output finalization -> indirect indexed draw. Explicitly ensure writes are visible to the vertex/index consumers too.
- Use the existing compact pass's dummy dispatch when the count is zero and guard valid count/error in the future mesh body; direct dispatch debug API rejects zero dimensions. A zero indirect draw must be checked separately.
- Deko3d exposes 16 uniform and 16 storage buffer slots; do not hard-code scratch bindings over guest resources. Allocate/validate slots from translation reflection and keep logical task/mesh resource state distinct from physical compute bindings. nxnative dm/gfx/nvn/dmsh_abi.h and mkw-recomp runtime/gfx/vk/exec/vk_draw_internal.h identify task SSBO c0 base 0x670 and mesh 0x770. Do not substitute conventional compute's 0x310.
- Same-queue ordered reuse needs a proved memory dependency; reuse across in-flight submissions or queues needs ownership and fences. The previous planner is not a GPU allocator.

### Reuse existing decoder, not a new compiler

The original Ounce2NX archive's bundled Ryujinx already implements AIsberd (0x923), AStageOut/ISBEWR (0x927), small-integer shared-memory accesses and optional AoS-to-SoA mapping in InstEmitAmpereMem.cs. IGpuAccessor defines QueryAmpereStageMemory. Previously the fork's xlate/Program.cs never supplied those offsets. The new opt-in mesh-body mode provides them and selects compute translation, leaving ordinary jobs unchanged. The body is NOT an executable implementation of a mesh pass: it has no stage initialization, payload import/export, output finalizer, or verified bindings. It must not be packed or dispatched. Preserve the existing stage-count and vertex-output rules when wrapping it; e.g. skipped initial zero-count stores require zero-initialized stage memory.

## Implemented

- tools/shaders/o2n_mesh_isbe.py parses NVN2 controls and vertex/per-primitive SPH output masks. Separates logical task payload, vertex/primitive SoA blocks of 32, extra ISBE scratch and count/index bytes. Aligns storage; validates lengths/limits; detects known ordinary guest shared-memory opcodes; reports stage memory beyond the provisional 48 KiB budget instead of silently clamping. This does not include translator-added scratch or certify total occupancy. Non-spilled layouts only; further AoS mapping, unsupported system values and dynamic access patterns still need evidence.
- CPU output oracle decodes count byte +3 and indices from +4, all per-vertex and per-primitive raw attributes, rejecting invalid counts or indices. Corner expansion preserves separate per-primitive values for future conventional vertex generation; no interpolation or pixel interface linkage yet.
- tools/shaders/o2n_mesh_body.py consumes the private capture, verifies both normalized runtime keys and complete raw SHA256, preserves variants, separates executable body and constants, writes diagnostic jobs and blockers into a fresh directory. Isolated identifiers are not runtime keys. Mesh bank 26 follows the existing emitter comment (mesh/hull); task bank deliberately not guessed. The stage resource ABI remains pending.
- xlate/Program.cs mesh-body option guarded by explicit logical stage, offsets, workgroup dimensions and shared size; results marked body_only. Normal modes reject these job fields. No actual C# compilation or translation performed in this environment.

## Validation

Ran python -m unittest discover -s tests/shaders -p 'test_mesh_*.py' -v in the local isolated work tree containing the two new test files: 6/6 passed (0.222s). Includes 5,000 randomized layout cases, byte-exact cross-block vertex/index decoding, per-primitive attributes, corner expansion, zero output, out-of-range data and capture hash rejection. Independently imported the supplied nxnative dmsh_meshstage.info and memory and compared 5,000 other randomized non-spilled task/mesh layouts: all byte offsets and total sizes matched. Synthetic only, not real Drive shaders. Earlier planner/capture suites not rerun here.

Published file hashes matched the local files: o2n_mesh_isbe.py 9e6f92a31c4733d140c90bf02d48cbca70a897df; test_mesh_isbe.py f2625371ffddb5ebfb386cce5e8ee0f1ec31200c; o2n_mesh_body.py 843dc6d5d1b3efc7b0993ba192ed6c3a48026479; test_mesh_body.py 0a3908e2188e012c1ce847d031624e5a0fa14384; Program.cs e7dc4025f0452fbdf5e2001295d5d2a16634ebe0 (modified source only, uncompiled).

## Next actual work

After extracting the real Drive archive privately, prepare diagnostic jobs:

```
python3 -I tools/shaders/o2n_mesh_body.py private/mesh-capture private/mesh-body
dotnet external/xlate/o2n_xlate.dll mesh-body private/mesh-body/jobs.json private/mesh-body/glsl
```

Use a translator built from the updated fork. This is a diagnostic invocation, not the ordinary shader build. Do not upload the generated code or private capture. Inspect decoder errors, reflection and shader body shape. Implement wrapper generation and exact output packing with per-primitive flat data and correct pixel-stage linkage, resource remapping and final draw counts; use mkw-recomp's compute wrapper as conceptual MIT reference, not its Vulkan device-address or desktop scratch scheme. Then implement Deko3D commands and bounded arena lifecycle. No compiler toolchain, actual Drive archive or physical console was available here; no claim of completed A/B/C runtime support.
