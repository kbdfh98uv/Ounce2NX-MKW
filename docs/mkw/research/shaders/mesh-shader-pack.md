# Native Mesh Shader Pack

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../../final-status.md).

Implementation: [759aa4d](https://github.com/kbdfh98uv/Ounce2NX-MKW/commit/759aa4d84e5238ba88f61ab91ad4bea50f04eaa1). Independent experimental host pack builder and portable C reader; no changes to the conventional pack ABI or NVN draw stubs.

## Format and memory contract

`shaders.mesh.pack` uses O2NMSPK1, little endian. Header 112 bytes: magic, ten u32 fields (module/program counts, index/file bytes, compact/prefix/scatter IDs, maximum compute and graphics scratch, reserved zero), original main NSO build ID (32 bytes), SHA-256 of the first 80 header bytes and the following index tables. Module records are 64 bytes: role, aligned offset, DKSH/bind/guest-c1 lengths, scratch, shared memory, local size, SHA-256 of the whole module bundle. Program records are 136 bytes: three original u64 keys (task zero for direct mesh), task/mesh/adapter IDs, seven O2nMeshLimits words, primitive mode, reserved zero, translated pixel source digest and exact external conventional pixel entry digest. Program table sorted lexicographically by unsigned original keys. Helpers have separate IDs and fixed bindings documented in their GLSL. Module bundles are 256-byte aligned; DKSH is followed by the exact O2NMRB01 plan and original guest c1 if needed. The latter is distinct from compiler-generated DKSH constants.

Limits are provisional, not measured MKW requirements: 256 modules, 512 programs, 256 MiB file, 8 MiB single DKSH, up to 508 bytes per binding plan, 64 KiB guest c1. Index storage is exactly 112 + 64*M + 136*P bytes, at most 86,128 bytes (84.11 KiB). Scratch ceilings follow original Ounce2NX (compute 1 MiB per warp, graphics 128 KiB); they do not imply a global RAM guarantee. Compute local size limited to 1..32 threads, y/z=1, shared <=48 KiB. At least one worst-case task must fit the existing 32 MiB mesh geometry planner. No code memory or scratch allocation is done by this reader.

## Offline builder

`tools/host/o2n_mesh_pack.py` validates the main NSO header/build ID, capture identity and raw SHA-256, then recomputes the ISBE layout, wrapper source, contract and resource binding plan against the translated GLSL/reflection. Ambiguous raw variants sharing a logical stage/key and duplicate runtime tuples fail closed. Explicit original task/mesh/pixel pairing evidence and verified linkage inputs must be supplied; the tool does not independently establish the correctness of that evidence. It reuses o2n_mesh_vertex.generate and pair_limits. Invokes an explicitly supplied UAM compiler with the original stage CLI, validates DKSH structure and stage type (DkshProgramType, not DkStage), local/shared dimensions and scratch. Compiles identical source/physical-stage pairs once per run; deduplicates byte-identical module bundles within each role. Does not persist a compilation cache between runs. Exact external pixel entry looked up by key via on-disk binary search of shaders.fix.pack then conventional parts; validates fragment DKSH and records hash rather than duplicating code. Correspondence between the translated pixel GLSL and that compiled entry still needs verification with actual compiler provenance. Creates a fresh output directory via same-filesystem staging/rename only after successful build, with SHA-256 receipt and runtime_ready=false. No game data committed.

Usage (private inputs/output only):
```
python3 -I tools/host/o2n_mesh_pack.py MANIFEST.json CAPTURE_DIR GLSL_DIR WRAPPED_DIR /path/to/uam NEW_DIR
```

Manifest schema 1: main_build_id (64 lowercase hex), main_nso and conventional_pack paths relative to the manifest, programs array. Each row: task (ts-key-rawhash stem or null), mesh (ms-key-rawhash stem), pixel_key (16 lowercase hex), pixel_glsl (path relative to manifest), link (schema 1 inputs as defined in mesh-vertex-adapter.md), child_limit (1 for direct mesh), evidence (nonempty description of verified original pairing). No placeholder manifest is asserted to be a real game pairing. Output is private and diagnostic until the gates below are satisfied.

## C reader

include/o2n/mesh_pack.h and src/common/mesh_pack.c: caller-supplied read-at function and resident index buffer. Probe obtains exact allocation size; open reads/validates index once, including SHA-256, sorted unique keys, role IDs, spans, bounds, resource limits and existing C planner. Pure binary search does no I/O, hash or heap allocation. Module load reads only the requested bundle into caller storage, validates actual DKSH header/program, binding structure and SHA-256. External pixel-entry helper compares its digest once when caching the selected module. Reuses original codec.c SHA-256 (hardware instructions via libnx on Switch, portable SHA on host). Hashes detect corruption, not authentication of an untrusted pack. Caller owns file lifetime, immutable index, loaded module lifetime and future caching/eviction. A failed load must not be executed. src/common is already selected by app/Makefile; no devkitPro cross-build performed.

## Host validation

`O2N_DEKO_INCLUDE=/tmp/deko-mb-include python -m unittest discover -s tests/shaders -p 'test_mesh_*.py' -q`: 46/46 methods passed, 20.691 s, zero skips. Four new methods use a simulated UAM executable writing structural synthetic DKSH (not real Maxwell instructions), real Python pack builder and actual C99 reader linked with existing codec/util/mesh_plan. Test three programs with seven unique modules (including three helpers), reuse adapters, direct and task mesh, retain 256-byte original c1, exact fix-pack/part precedence, reject changed pixel entries, verify each lazy bundle/hash, reject undersized buffers, wrong build ID, truncation, malformed metadata even with recomputed index digest, invalid DKSH type and binding headers, changed code bytes, duplicate tuple, altered wrapper binding and missing external pixel. A 512-program directory was tested with 10,000 random lookups, no extra read-at calls. Prior synthetic GL task-to-pixel, resource binding and recorder tests reran on llvmpipe. Published four blobs matched local tested hashes. No actual UAM, DKSH execution or game mesh shader was tested; no FPS claims.

## Remaining gates

Actual private Drive archive and all 26 shader bodies/reflectors, original program pairing and real pixel linkage; compile with patched UAM, verify physical binding assignment and original pixel provenance; resolve remaining push/deferred and dynamic binding ABI where demonstrated; create actual game pack; wire reader and code residency/cache into Deko3D mesh executor, bounded arena/fences and eight NVN commands; full devkitPro build and hardware validation. This closes the independent pack format and host-tested writer/reader implementation, not the real-game executable mesh pack. Do not advertise mesh capability or claim hardware-only validation remains.

For the current targeted real-data capture and reviewed pixel compilation workflow, see [Real MKW Shader Pack](mesh-real-pack.md). The original builder remains available; no game shader data have been added.
