# Meshlet Native Compatibility: compute wrappers

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../../final-status.md).

Implemented in [3ae169c](https://github.com/kbdfh98uv/Ounce2NX-MKW/commit/3ae169c8905a305a9a2281689c38ee256261f96e). Experimental offline wrappers for diagnostic Ryujinx mesh bodies; not a complete NVN renderer and not a shader pack.

## Reference and scope

Read the supplied nxnative dm/gfx/tools/dmsh_meshstage.py (object/mesh entry functions, payload word conventions), mkw-recomp sm86/translate/glsl/head.py (task/mesh compute wrapper and output handling), original Ounce2NX Ryujinx InstEmitAmpereMem.cs (AIsberd/AStageOut), CodeGen/Glsl/Declarations.cs and ResourceManager.cs (shared_memory declaration and support resources), and the current fork's prior mesh-body implementation. Preserve ISBE semantics already modeled by the previous host layout oracle. Use independent bounded SSBO output rather than the Vulkan device-address buffers or Metal entry functions. Existing Deko3D/Drako3D synchronization research applies. No third-party driver or new dependencies imported.

## Contract

- tools/shaders/o2n_mesh_wrap.py takes a private mesh-body job and its translated GLSL/reflection, checks the expected source shape, renames main to o2n_mw_body, appends a real compute entry point, and writes .comp and JSON contracts into a separate fresh directory. No change to normal translation or pack paths. Explicit runtime_ready=false. Translator notes, unexpected stage/shared declarations, physical grid builtins, insufficient binding slots, and unsupported layout shapes are blocked; failure is recorded per job.
- Task: zero stage shared memory in parallel, barrier, write original logical task ID (first_task + local batch index), barrier, execute original body, barrier, export payload words and child count from the second payload word. No count clamping. The existing compact pass validates counts, writes stable global task/child IDs, and emits indirect dispatch xyz, valid count and error flag.
- Mesh: guard valid compact count AND error before consuming the map; verify global task ID is within the batch and child ID within the selected limit. Subtract first_task for payload lookup; copy payload into local shared memory and put the child ID in workgroup word and payload word zero (nxnative hardware model). For direct mesh without task, use first_task + local group. Zero stage memory and order accesses with barriers. Decode primitive count byte +3 and index bytes +4 from ISBE, validate all live indices, export raw per-vertex and per-primitive words in original field order, absolute 32-bit vertex indices, and per-group primitive count. 0xffffffff is an error sentinel, zero is legitimate empty geometry. No writes to unused index slots; a later finalizer must consume counts, never draw the whole reserved capacity.
- Params std140 four u32 values (tasks, first_task, child_limit, capacity); one-dimensional batches; provisional <=256 tasks, <=32 children, <=8192 mesh groups. Source guard does not replace host validation of bound buffer extents or dispatch shape. Require single-warp bodies (1..32 lanes), aligned payload sizes, mesh max 1..255 primitives (byte-count model), checked ISBE shared allocation plus declared auxiliary shared memory <=48 KiB. Guest LDS/STS overlap, AoS variants, unresolved logical builtins and wider shapes still require analysis.
- Buffer bindings selected from explicit GLSL declarations and reflection: free uniform slot 0..5 and free SSBO slots 0..15. Host must bind valid extents, preserve guest resource mapping and order every dependency. This is not a claim that UAM accepts all generated bindings. pair_limits() requires an explicit original program pairing, equal payload stride for task+mesh, and one output slot per direct mesh group. It returns matching O2nMeshLimits fields. No heuristic pairing.
- The C planner now allocates a separate 256-byte-aligned mesh_counts region (one u32 per reserved mesh group). All other regions remain bounded and no runtime ABI consumers existed yet. Buffers for unused primitive attributes may be omitted. Arena lifetime and GPU fences remain unimplemented.

## Validation (host)

Executed python -m unittest discover -s tests/shaders -p 'test_mesh_*.py' -v in an isolated work tree containing the actual modified planner, prior ISBE tests, and new wrapper tests: 16/16 passed in 1.223 s. Includes prior 10,000 random C layout cases and 10,000 stable compactions, 5,000 ISBE layouts, 6 wrapper contract methods and 2 real synthetic compute pipeline integration methods. Other earlier capture/body preparation suites were not part of this run.

OpenGL 4.3 surfaceless EGL, software renderer llvmpipe (LLVM 19.1.7, 256 bits). Compiled/linked and ran generated task and mesh GLSL and the actual existing mesh_compact.comp. With three tasks starting at logical ID 100, child counts [0,2,1], the stable map was [(101,0),(101,1),(102,0)] and indirect dispatch args [3,1,1,3,0]. Verified all 65 vertices with seven raw attributes in each of three meshlets across 32-vertex blocks, separate primitive attributes, exact indices [0,32,64] plus meshlet vertex base, and untouched unused slots. Reduced child cap to 1: compact emitted [1,1,1,0,1] and the mesh dummy dispatch left output counts untouched. Independent direct-mesh test emitted zero primitives and rejected an invalid index with sentinel, no index writes. GL memory barriers used between passes. This tests synthetic bodies, not Ampere machine-code translation, actual game shaders, UAM/DKSH, Deko3D or Switch hardware. No rasterized pixel test.

Published all six modified/new blobs match local tested hashes:
- o2n_mesh_wrap.py 1a37af7b9649439f0990ca4d1c64067c3ff0c1d5
- test_mesh_wrap.py 7794d3c9c75f271a060f6a41a426ebc689c1c11f
- test_mesh_wrap_gl.py 17ac87d855c20177f4cfa8d6eb56098625803c77
- mesh_plan.h 1414065472a9ee8aa286d74a2df9b39b68046b7e
- mesh_plan.c 1bd6330ebaefe55e6a8c87fc0ef840da0e785c86
- test_mesh_plan.py 935a706ed801e0266638214302f18908dd0562ea

## Next use

After actual private capture and mesh-body translation, run:
```
python3 -I tools/shaders/o2n_mesh_wrap.py private/mesh-body private/mesh-body/glsl private/mesh-wrapped
```
Keep all generated game-derived sources and data private. Inspect wrapper_report.json. Actual Drive package, translated body, dotnet, uam, and console are unavailable in this environment. No real MKW shader compiled. Next implement bounded geometry finalization (compaction of live indices, per-primitive corner expansion if required, indirect draw arguments and vertex/pixel interface), preserve logical stage resource ABI, then Deko3D arena/command integration with Full ordering before indirect commands and fences for reuse. Do not enable existing mesh stubs or advertise support until those requirements and tests are met.
