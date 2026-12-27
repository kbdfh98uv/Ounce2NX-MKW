# Native Mesh Vertex Adapter

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../../final-status.md).

Implemented in [37fcbe1](https://github.com/kbdfh98uv/Ounce2NX-MKW/commit/37fcbe16947459699e5b4337cb808c693bcfcb7a). Experimental offline GLSL vertex-pulling generator and complete synthetic OpenGL rasterization test. No NVN hook, DKSH pack, or Deko3D execution change.

## Linkage contract

tools/shaders/o2n_mesh_vertex.py accepts the mesh wrapper JSON, the selected fragment GLSL and an explicit linkage JSON, schema 1, with inputs [{location, generic, type, interpolation}]. Each row names the verified original generic and its conventional fragment input location. It does not guess original program pairs or infer generic mapping from location numbers. It checks the restricted explicit-location GLSL input declarations, complete coverage, exact types, interpolation, component presence and ambiguity. Float data is read by bit reinterpretation; integer varying types are flat. Smooth, flat and noperspective are supported in the generator; the spelling of the interpolation qualifier is preserved to avoid a GL link error encountered when implicit smooth was paired with explicit smooth. Inputs must occupy contiguous components starting at x. Missing fields, mixed vertex/primitive components in a varying, system outputs, points, and unsupported fragment system inputs or declarations are rejected. This is a restricted diagnostic parser, not a full GLSL front end or proof of arbitrary source semantics.

- Vertex-only mode (primitive_mode=0): directly use gl_VertexID as the absolute generated vertex index. One SSBO for vertex records.
- Primitive mode (primitive_mode=1): gl_VertexID is the source corner ID, primitive index is corner / topology, original vertex index is source_indices[corner]. Three SSBOs: vertices, source_indices, primitives. Flat data is identical on all corners of each primitive even when adjacent primitives share vertices.
- Export only requested conventional varyings and the four position components. No new geometry buffers or expanded vertex records. The existing finalizer and planner already account for the source/compact index storage. Extra SSBO indirection and bandwidth in primitive mode are not benchmarked on Maxwell.
- Caller must select the identical primitive_mode for the finalizer, ensure all buffer ranges are valid, use zero base vertex and first instance per the existing indirect args contract, and preserve producer-to-consumer ordering. The vertex adapter has no independent bounds check; the wrapper/finalizer and host contracts must be satisfied. Bindings are logical GLSL 0..2; final UAM reflection, physical stage slots, NVN resource mapping and clip/depth conventions still require integration. Pixel source is not changed. Adapter contract is runtime_ready=false, carries pixel hash, and CLI adds the mesh-contract hash.
- Reference study: nxnative dmsh_meshstage.py describes generic/SPH output components and primitive system values; mkw-recomp sm86/translate/glsl/head.py describes pixel interpolation and conventional graphics vertex adapters. New generator uses the fork's existing compact corner-index ABI rather than copying either backend.

## Host verification

Local isolated work tree used published wrapper and finalizer blobs (verified hashes). Ran python -m unittest discover -s tests/shaders -p 'test_mesh_*.py' -v: 29/29 methods passed in 1.443 s, zero skips. New tests: three linkage/generator methods and two GL rasterization methods. Earlier mesh suites also passed.

Headless EGL/OpenGL 4.3, llvmpipe LLVM 19.1.7. Both rasterization tests run the actual synthetic task wrapper -> compact -> indirect mesh wrapper -> finalizer prefix -> indirect scatter -> generated vertex adapter -> fragment -> glDrawElementsIndirect (byte offset 32). Two task groups produce one live meshlet; four vertices and two triangles share vertices; six indices are drawn. Vertex-only indices [0,1,2,0,2,3], primitive mode [0,1,2,3,4,5]. A 64x64 RGBA8 framebuffer verifies two interior pixels against interpolated UV and exact flat material values 17 and 231 (within one byte tolerance), plus an untouched exterior pixel. Both modes also test invalid count producing zero draw and untouched pixel. No intermediate CPU geometry/count readback before rasterization. GL memory barriers between passes. The test initially exposed an explicit/implicit smooth qualifier mismatch, corrected in the published code.

Published blob SHA matches:
- tools/shaders/o2n_mesh_vertex.py 356774922a352b1780425a7b9cabd37d76e87075
- tests/shaders/test_mesh_vertex.py eb3dd4210476d04a01b7a1455120f64e0ef7c730
- tests/shaders/test_mesh_vertex_gl.py 54be4eb4be72bde0106395da0f36c71fafcb5df6

## Next

Run privately after actual pairing and real mesh/pixel translation:
```
python3 -I tools/shaders/o2n_mesh_vertex.py MESH.json PIXEL.glsl LINK.json private/mesh-adapter
```
Output adapter.vert and adapter.json are diagnostic only. Need real Drive shader/control package and actual translated pixel interface to determine whether any unsupported features block MKW, including primitive ID/layer/viewport, point size, component masks, clip/cull/depth and provoking vertex behavior. No actual MKW shader, UAM/DKSH compilation, or Switch hardware test in this work. Next implement logical task/mesh resource remapping and pack metadata, compile actual shaders, then bounded Deko3D execution/arena lifecycle. Do not advertise complete mesh support or enable the current eight NVN draw stubs.

### Sparse fragment interface

A schema-1 link row may include `components`, a sorted list of original IMAP lane indices. This supports the translator's wider vec4 interface without expanding the stored mesh attributes. A conservative source check rejects macro ambiguity, bare vector reads and dynamic indexing, and verifies each literal swizzle reads only those lanes. Inactive output lanes are zero-padded in the vertex adapter; original active lane indices and interpolation are unchanged. The real-pack builder independently compares the mask with the original SPH. No tuple authorization follows from this static proof.
