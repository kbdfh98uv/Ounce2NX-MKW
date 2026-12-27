# Native Mesh NVN2 Integration — diagnostic replay and service bridge

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../../final-status.md).

Implementation: [eadf822](https://github.com/kbdfh98uv/Ounce2NX-MKW/commit/eadf822fa0db378a1178e3195c802e4c944aedc1). This is partial integration, not an enabled mesh renderer.

## ABI and discovery

The supplied nxnative dm/gfx/nvn/hle_nvn.c and mkw-recomp runtime/gfx/nvn/api/nvn_api_state.c agree on the 1D DrawMeshTasks signature (command buffer, int first, int count). nxnative also records DrawMeshTasksIndirect (GPU address, with indirect words count/first). Preserve the address and never read it at recording time. The six other 3D/multidraw calls remain stubs. Actual MKW SDK verification remains needed. Control tags 6/7 identify task/mesh from the validated header; assuming logical program mask bits 6/7 is provisional, not verified by the resource-stage mapping alone. Log original raw masks and candidate tuples, even if the pack is absent. A candidate pixel key is only accepted when there is exactly one non-mesh member; actual fragment entry identity is checked separately.

Boot supplies all 32 bytes of the selected main NSO's build ID. The service tries the private shaders.mesh.pack once at first replayed mesh draw. Exact index allocation; no eager module loading. Selection uses exact task/mesh/pixel tuple, distinguishes missing task from invalid stage, caches both positive and negative lookup until binding changes. Pixel identity is checked against the actual conventional pack entry (including original fix-pack precedence); shader swaps and depth-off replacements are rejected. SHA verification streams with 4 KiB temporary storage, once per selection change, not once per draw. Bounded trace (256 distinct combinations, about 8 KiB) and sampled draw diagnostics avoid unbounded log growth. No game binaries committed.

## Runtime and lifetime

The actual nvn.c recorders and nvn_dk.c replay now recognize typed 16-byte records and diagnostic selection. Mesh programs do not enter the ordinary program loader. Ordinary binding paths remain present; their complete behavior has not been re-certified. Invalid mesh resource records latch a fault. Mesh draw replay logs the tuple, mask, pack and pixel match, resource status and estimated 8 MiB planner batch. It counts the draw as skipped; it does NOT call the GPU executor.

The separate nvn_mesh_session.c service bridge links a verified file-backed pack to one global arena, resident module array, exact largest-bundle staging, and stream. CPU allocation is capped; GPU allocation is lazy. One recording lease per list, seal before original ring slice fences, mark submitted only after successful submission; failure quarantines. Same-queue reuse and cross-queue busy checks follow the arena contract. Reject any draw that cannot fit in full before recording; automatic split semantics not yet proven. The actual ring begin/submit, queue close and device reset have conditional lifetime hooks. The global session is not yet prepared or used for GPU draws; no active mesh leases in normal game execution. Do not assume the hooks are safe on real hardware before cross-build and tests.

## Verification

Local isolated source tree, published 11 implementation/test blobs matched exact local hashes. Three test_mesh_nvn.py tests passed (6.750 s): actual extracted API recorders plus original list walker, extracted bind_program with mock ordinary driver, exact file/build ID lookup, external pixel entry, 10,000 warm selections, trace dedup/cap, invalid and missing tuples. Eight test_mesh_exec.py tests passed (8.980 s), including two new session tests with real Deko3D declarations and simulated API: file-to-fence, bounded CPU and GPU storage, full-draw preflight, warm residency, busy queue and uncertain submit quarantine. Total 11/11 targeted methods, five added. Full 57-test regression attempt exceeded the execution limit; not certified. Boot/header edits reviewed at source level only. No full nvn.c/nvn_dk.c cross-build, actual UAM output, Switch execution or performance measurement.

## Remaining gates

Obtain the actual private Drive archive, original shader bodies, translated reflection and linkage; verify masks and push/deferred semantics, generate real private pack with UAM; prepare actual GPU session, supply verified resource banks, conventional fragment object and fixed state, restore state and invalidate caches. Implement GPU-side indirect input and remaining six variants from demonstrated signatures; prove safe split and busy continuation rather than dropping draws. Full devkitPro build, regression and hardware certification. Do not advertise mesh capability until these are addressed.
