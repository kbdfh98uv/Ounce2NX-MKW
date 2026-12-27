# Mario Kart World 1.8.0 — remaining work and acceptance checklist

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](final-status.md).

**Final hardware evidence** · [Run twelve on main](research/boot-12.md) (2026-12-21) · [Later memory tests on Windows branch](https://github.com/kbdfh98uv/Ounce2NX-MKW/blob/e9734ec7ae29da9b727db8ec9f679a2b2402acfb/docs/mkw/research/memoria-2026-12-22.md) (2026-12-22)

The later [22 December memory report](https://github.com/kbdfh98uv/Ounce2NX-MKW/blob/e9734ec7ae29da9b727db8ec9f679a2b2402acfb/docs/mkw/research/memoria-2026-12-22.md) on `windows-native-support` records five console logs. In the final run the owner reported seeing the loading screen; the log recorded 272 presentations, approximately 287 MiB of free process memory, and a graphics-driver memory failure. That is not proof of the menu, a playable race, stable performance or correct rendering. Subsequent experimental changes on that branch were not tested on physical hardware; they were not merged into `main`.

This is an archived backlog, not an open roadmap. Checkboxes retain their original verification meaning; unfinished tasks have not been marked complete merely because the project ended.

**Target:** Mario Kart World 1.8.0 on stock Nintendo Switch V1 (Maxwell GPU, Cortex-A57, 4 GB physical RAM).

**Primary acceptance goal:** complete one race from menu to results without a crash or out-of-memory failure. A stable 30 FPS is a target, not a demonstrated result.

This is the consolidated engineering backlog. It deliberately separates **implemented**, **host-tested**, **cross-built**, **console-tested**, and **gameplay-verified** work. A parser test, synthetic GPU test, successful NRO link, or host-side scan must never be described as proof of game execution. The first physical guest run is now documented separately from gameplay.

## Status vocabulary

- [ ] **Not implemented / not integrated:** code or wiring is still missing.
- [ ] **Implemented, validation pending:** code exists, but the required test has not passed.
- [ ] **Host-tested only:** portable tests pass; Switch behavior is unknown.
- [ ] **Cross-build passed:** the relevant Switch target compiled in CI; this does not prove it boots.
- [ ] **Console-tested:** tested on physical Switch hardware with retained logs.
- [ ] **Gameplay-verified:** demonstrated in the actual MKW build under the stated conditions.
- **Conditional:** investigate whether MKW 1.8.0 actually uses the feature before implementing it. Do not add support for an unused API merely to make an API checklist look complete.

The checkboxes below are open work items, not claims that every listed feature is definitely required by MKW. Close an item only with the evidence specified.

## Current verified state and immediate blocker

- The repository now contains a multi-version MKW profile: games/mario-kart-world/profile.ini plus versions/917504/version.ini.
- The profile pins numeric update version 917504 and five full 32-byte NSO Build IDs (main, rtld, sdk, subsdk0 and subsdk1), transcribed from the sanitized owner-supplied [local inventory](research/local-inventory-180.md). This environment has not independently rescanned the original dump.
- scripts/verify_mkw_identity.py checks the profile table, all five local NSO headers, the main.npdm program ID (to prevent reusing the game's own ID), and the Product.180 marker in the sibling RomFS. It does not infer the update version from the source directory name.
- The [MKW profile identity workflow](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/48183542745) passed public-tree validation and six synthetic host tests. These fixtures verify the checker logic; they do not validate the original game files.
- The earlier Mesh certification helper collision was fixed by renaming u32 to read_le32 in commit [4b57363](https://github.com/kbdfh98uv/Ounce2NX-MKW/commit/4b57363c133316d8f3ef35105305d8774cd2ca6e). The follow-up [Mesh certification workflow](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/48181454933) completed successfully and uploaded the standalone synthetic NRO artifact.
- Actual deep local preflight and first physical guest execution passed: see [hardware report](first-boot-2026-12-10.md). Original MAIN reached graphics initialization, then data-aborted at `main+0x69c020` (FAR `0x20`, X9 zero). No usable game image, menu, race, gameplay memory fit or FPS result. Conventional shader pack absent in this run.
- The second physical run confirmed NVN2 `231.39` and passed `main+0x69c020`. MAIN then waited at `+0x69c078` with an initialization worker blocked opening `chat:u`. The boot changes and the 1,472 MiB sampled peak are recorded in the [second physical boot report](second-boot-2026-12-10.md).
- The third physical run loaded 3,893 shaders, created the fifth queue and reached offline GameChat camera initialization, then aborted in its worker. Matching SDK and MAIN analysis confirms reversed native-image builder fields. The fourth run confirmed native camera image resolution. [Third physical boot](third-boot-2026-12-10.md) · [Fourth physical boot](fourth-boot-2026-12-10.md)
- Run eight hit the unchanged 96-thread limit and recovered 46 MiB. Run nine stopped much earlier at MAIN+0x5d01c4. The [private replay](research/native-core-budget.md) reproduced the third null worker and passed with all five slots on the tenth profile. Hardware execution of the new candidate remains unverified.

Relevant implementation/evidence: [project status](README.md), [local 1.8.0 inventory](research/local-inventory-180.md), [identity reference](research/identity.md), [profile verifier](../../scripts/verify_mkw_identity.py), [memory implementation](research/ounce2nx/memory-implementation.md), [packed RomFS](research/ounce2nx/romfs-implementation.md), [Mesh hardware certification](research/shaders/mesh-hardware-certification.md).

---

## Profile identity and reproducible build

- [x] Commit the shared Ounce2NX profile with a stable, generated application title ID.
- [x] Add the numeric update directory versions/917504/ rather than trusting the local dump folder name (the supplied dump was stored under base).
- [x] Pin all five full 32-byte NSO Build IDs: main, rtld, sdk, subsdk0 and subsdk1, based on the sanitized local inventory report.
- [x] Add scripts/verify_mkw_identity.py to compare profile metadata, the five NSO headers, main.npdm's program ID and the Product.180 RomFS marker.
- [x] Add six synthetic host tests and a dedicated CI workflow; public-tree check and all six tests pass.
- [x] Run the verifier against the original local 1.8.0 ExeFS and its sibling RomFS; retain the sanitized output.
- [x] Confirm the local ExeFS/RomFS pair is the intended dump and the five full Build IDs match it.
- [x] Build and package the profile through the normal project scripts; install it on the target console and retain sanitized build/install logs.
- [ ] Review every future game-specific patch against the exact module Build ID, offset convention, expected original instruction, replacement instruction, reason, provenance and test evidence.
- [ ] Keep local configuration, game dumps, extracted code, generated title data and proprietary assets out of the public repository.

**Acceptance:** the actual local dump passes the verifier, the title package builds and installs without misidentifying another build, and subsequent patches remain tied to the matching module IDs.

## Runtime build, boot and diagnostics

- [x] CI built the complete game runtime (`o2n-game.nso` and `o2n-game.npdm`) on commit `2ae0a5a`.
- [x] Rename the colliding `u32` helper to `read_le32` in commit `4b57363`.
- [x] Follow-up CI built the standalone Mesh certification NRO and published the mesh-cert-switch-v1 artifact (run 48181454933).
- [x] Run runtime self-tests on physical Switch V1 and retain logs.
- [x] Verify title launch, runtime entry, loader, module mapping, relocations, and transition into the game's entry point.
- [x] Capture the first real boot failure with module, operation, result code, and relevant bounded diagnostics.
- [x] Capture crash diagnostics and retrieve the console log for this failure.
- [ ] Verify clean failure paths for other missing required features.
- [ ] Re-run the full CI and host test suite after each change; distinguish a runtime build from a game boot.

**Acceptance:** the actual 1.8.0 title reaches the game's entry point on stock Switch V1 with no unresolved loader or patch failure.

## CPU, ABI, SDK and Horizon services

Implemented work includes CASP and PACGA compatibility lowering, but host evidence is not physical Cortex-A57 evidence.

- [x] Applied the C classifier and rewriter to all 14,412,728 aligned text words of the five modules with zero rejected words. The [private regression](../../tests/profile/verify_mkw_workers.py) prints per-module totals. Runtime behavior outside the tested paths still needs validation.
- [ ] Re-run classifier and rewrite tests after every emitter or decoder change.
- [ ] Execute CASP tests on Cortex-A57, including all supported sizes/orderings and multi-thread contention.
- [ ] Execute PACGA compatibility tests on the console and validate the actual SDK call contexts. The current deterministic compatibility lowering is not an implementation of pointer authentication cryptography; document exactly which guest behavior it supports.
- [ ] Validate atomicity, memory ordering, alignment, exclusive-monitor behavior, and context switches on hardware.
- [ ] Audit stack/register preservation, exception paths, thread startup, TLS, and ABI assumptions for rewritten code.
- [ ] Inventory the actual SDK 21 instructions and system calls used by MKW 1.8.0. Investigate MTE, authenticated loads, and other newer instruction families only when present in reachable game code.
- [ ] Trace actual Horizon service calls and identify missing or semantically different services used before and during a race.
- [ ] Validate thread creation, priorities/affinity, synchronization objects, events, IPC, shared memory, filesystem services, and time/tick behavior as they are encountered.
- [ ] Do not fake success for unsupported services or replace unknown instructions with NOPs/arbitrary values.

**Acceptance:** all reachable CPU instructions and required OS services used on the tested boot/race path have a documented, semantics-preserving implementation and hardware test.

## RomFS and asset streaming

The local inventory reports 206,202 files, 123 directories, and 23,483,877,087 bytes (21.871 GiB). The actual image has 206,202 files, 124 directories including root, 23,500,548,960 bytes including layout/metadata and six parts. Host and SD SHA-256 verification passed, and console guest reads succeeded. Full access-pattern and race validation remain open.

- [x] Cross-build the packed RomFS runtime path; physical mount and successful guest reads observed.
- [x] Build a packed image from the verified 1.8.0 RomFS and run the full host verifier.
- [x] Transfer the multi-part image to the actual SD card using the staging/verification workflow.
- [x] Mount the actual packed image on Switch V1; successful guest reads include header and high logical offsets.
- [ ] Explicitly certify beginning/middle/end and cross-part reads, including race assets.
- [ ] Test large files, short reads, EOF, zero-length files, missing files, and malformed/mismatched manifests.
- [ ] Exercise simultaneous read requests and repeated open/close cycles; verify handles and buffers remain valid.
- [ ] Measure SD throughput, latency, peak resident memory, and metadata allocation on hardware.
- [ ] Verify recovery behavior after interrupted transfer; never launch from an incomplete staging directory.
- [ ] Document limitations: boot-time reader checks layout/length but does not re-hash every part; full SHA-256 verification currently occurs on the host/transfer path.
- [ ] Test compatibility with existing loose RomFS profiles and ensure packed-mode guards reject incompatible overlays/options.

**Acceptance:** the real packed 1.8.0 image mounts and serves the assets needed for boot and a full race, with no corruption, missing-file failure, or unacceptable memory overhead.

## CPU and GPU memory budget

The current lazy heap configuration is a foundation, not proof that a Switch 1 can hold MKW. The configured 9,728 MiB virtual reservation is not 9,728 MiB of physical RAM.

- [x] Run lazy heap setup, fault/commit, reclaim, and remap self-tests on Switch V1.
- [x] Record early boot/failure kernel, system-resource, lazy heap, runtime heap and GPU telemetry (no shader pack).
- [ ] Extend accounting to real shader residency and game workload staging.
- [ ] Measure peaks at boot, menu, course loading, race, results, and repeated transitions. Current periodic samples are not exact instantaneous peaks.
- [ ] Verify that reclaim never frees guest pages or GPU resources still in use.
- [ ] Test allocation failure and recovery paths under real memory pressure.
- [ ] Determine the actual MKW terrain/tile, texture, mip, render-target, command, shader-code, and queue-scratch working sets.
- [x] Run built-in sparse GPU virtual-pool, remapping, depth and readback self-tests on physical Maxwell.
- [ ] Validate real game mappings, resource lifetime and cache coherency during gameplay.
- [ ] Establish explicit budgets and safe eviction rules for textures, terrain tiles, transient geometry, shader code, and staging.
- [ ] Implement asset streaming/LOD or residency changes only from measured evidence and verified game behavior.
- [ ] Do not use SD swap, arbitrary live-buffer eviction, unsafe synchronization shortcuts, or misleading memory clamps as substitutes for a real memory plan.

**Acceptance:** repeated course loads and a full race complete on stock Switch V1 without OOM, invalid mapping, stale GPU data, or use-after-free; peak measurements and budgets are recorded.

## Shader extraction, translation and compilation

The local census reports 11,565 unique keys across Vertex, Pixel, Compute, Mesh and Task. The private conventional pack loaded on console contains 483 vertex, 3300 pixel and 110 compute entries. The corrected NDSR reader recovered 36 keys in one real AGL archive. Bank 24 now survives packing, and the 30 compute shaders that hit the normal UAM temporary limit have isolated DKSH candidates. Full RomFS coverage, the other GLSL emission failure and the candidates' numerical fidelity remain open. [Pack review](research/fork-pr-integration.md#actual-private-pack) · [NDSR and HMMA results](nvn2-boot-2026-12-10.md#private-agl-archive-results)

- [x] Validate the NDSR reader against the supplied private 1.8.0 AGL archive and identify the records it previously skipped.
- [ ] Reconcile normalized stage/key/control/variation sets against the reference inventory; investigate the 36-key numerical difference rather than treating a ratio as extraction recall.
- [ ] Confirm all shader variants and VS/PS pairings, including keys with multiple controls.
- [ ] Run the complete extraction and shader build pipeline on the local 1.8.0 data with the documented tool revisions.
- [ ] Build conventional Vertex/Pixel shaders to Maxwell DKSH and record per-key success/failure.
- [ ] Build Compute shaders and validate shared-memory, register, local-memory, scratch, image, sampler, and binding requirements.
- [ ] Investigate every failed translation/compile; prioritize shaders required for boot, menus, course rendering, characters, vehicles, UI, and essential effects.
- [ ] Validate floating-point precision, denormals, atomics, texture formats, image formats, and shader ABI against actual game behavior.
- [ ] Generate a versioned shader pack and verify key lookup, stage, digest, scratch requirement, and lazy residency in the runtime.
- [ ] Test cache invalidation and fix-pack rebuilds after tool, source, binding, or profile changes.
- [ ] Keep game-derived shader binaries and proprietary inputs private; publish only sanitized counts, hashes where safe, and reproducible tool instructions.

**Acceptance:** all shaders needed for the tested boot/menu/race path have matching, compiled Maxwell modules and load correctly on the console. Full census completion is a separate goal.

## Mesh and Task shader path

The fork has substantial synthetic infrastructure: parsing/research, wrappers, pack format, binding capture, resource state, arena/session management, encoder, indirect execution, synchronization, and a standalone diagnostic. Real MKW Mesh/Task rendering remains unverified and production replay must stay opt-in/disabled until qualified.

- [x] Fix the `u32`/libnx typedef collision in the standalone Mesh certification source (`4b57363`).
- [ ] Complete the follow-up NRO cross-build and publish its artifact.
- [ ] Run conservative and candidate synchronization policies on physical Switch V1; retain logs, verifier output, driver errors, and GPU timestamp data.
- [ ] Stress fences, queue retirement, resource lifetime, state restoration, repeated batches, capacity limits, and failure/quarantine paths on hardware.
- [ ] Verify actual MKW NVN2 Mesh/Task descriptor ABI, count/first layout, task/mesh/pixel tuple, resource bindings, push data, and lifetime rules against the private 1.8.0 capture.
- [ ] Complete extraction and translation for the actual Mesh/Task records, not just synthetic modules.
- [ ] Validate wrapper semantics and generated geometry against known reference output.
- [ ] Compile the actual required Mesh/Task shader modules for Maxwell and check scratch/register/shared-memory requirements.
- [ ] Integrate real replay behind an explicit opt-in only after the synthetic hardware gates pass.
- [ ] Compare real output with the game's expected geometry; validate indirect dispatch/draw arguments and all compute-to-graphics barriers.
- [ ] Verify coexistence with conventional graphics/compute and correct restoration of NVN state after mesh execution.
- [ ] Measure arena high-water, shader residency, queue scratch, fence wait, and GPU time under actual game workloads.

**Acceptance:** real 1.8.0 Mesh/Task workloads render correct geometry on Switch V1 without corrupting conventional graphics, leaking resources, or violating synchronization. Synthetic PASS alone does not close this section.

## NVN, Deko3D and presentation

Do not attempt to implement every NVN feature indiscriminately. First establish which operations MKW actually calls on the required path.

- [ ] Collect a sanitized runtime census of NVN entry points and command opcodes used during boot, menu, course load, race, and results.
- [ ] Compare that census against implemented handlers and `OP_UNSUPPORTED` diagnostics.
- [ ] Implement and test only the missing operations that are actually required; retain explicit failures for unsupported, unused paths.
- [ ] Validate command-buffer recording/replay, queue submission, resource hazards, fences, barriers, and cross-queue ordering.
- [ ] Validate image layouts, tiling/block-linear formats, depth/stencil, MSAA, resolves, copies, samplers, views, and format conversions used by MKW.
- [ ] Validate framebuffer/render-target state, blend/depth/raster state, viewport/scissor, primitive/index formats, and indirect draw behavior.
- [x] Confirm a [copied guest frame with nonuniform source RGB samples](research/boot-12.md).
- [ ] Validate swapchain creation, image presentation, resize/rotation, frame pacing, and error recovery.
- [ ] Audit NVN features such as HDR, VRS, dirty tile maps, ray tracing, and GPU-generated commands as **conditional**: implement only if the game's required path uses them.
- [ ] Verify all graphics resource lifetimes and state restoration around the experimental Mesh path.

**Acceptance:** no required NVN operation on the tested game path is silently unsupported, and rendered output is correct and stable.

## Input, audio, video and other game services

These areas must be measured from actual game execution; their presence in the SDK does not prove MKW uses every feature.

- [ ] Validate controller discovery, button/axis mapping, analog range/dead zone, hot-plug, and input latency.
- [ ] Validate audio device initialization, output format, mixing, timing, volume, and sustained playback during a race.
- [ ] Validate video playback for required intro/staff-roll or other reachable clips, including the actual codecs and memory usage. Do not treat optional video as a boot blocker unless the game requires it.
- [ ] Validate filesystem/content services, save data, settings persistence, and clean shutdown.
- [ ] Validate network/online services only if required for the chosen offline acceptance path; online functionality is not part of the first-race acceptance gate.
- [ ] Record every missing service with the first call site, parameters, result, and whether it blocks offline gameplay.

**Acceptance:** all services required to launch and complete the offline race path work reliably; optional online/full-feature coverage remains explicitly separate.

## Game-specific performance and visual reductions

Performance patches come after correctness and must preserve simulation timing.

- [ ] Establish a stock-clock baseline before applying optimizations.
- [ ] Confirm that configured render-size changes actually alter MKW's internal render targets and allocations.
- [ ] Validate resolution scaling, dynamic-resolution floor, UI resolution, aspect ratio, and presentation dimensions.
- [ ] Measure shadow-map sizes, shadow distance, terrain LOD, texture/mipmap residency, post-processing, particles, reflections, and other expensive effects.
- [ ] Create game-specific patches only after verifying the exact 1.8.0 code path and original instructions.
- [ ] Measure each change independently; keep a record of visual/correctness regressions and performance impact.
- [ ] Ensure reduced rendering work does not alter physics, race simulation, animation timing, or game speed.
- [ ] Treat overclocking as a separately reported experiment, not the stock Switch V1 result.

**Acceptance:** each optimization has reproducible before/after frame-time and correctness evidence. No claimed improvement from a presentation cap alone.

## Hardware gameplay validation and performance report

- [ ] Boot the installed 1.8.0 title on stock-clock Switch V1.
- [ ] Reach the title screen and main menu.
- [ ] Navigate menus and select an offline race.
- [ ] Load a course and verify terrain, sky, characters, karts, UI, effects, and audio.
- [ ] Complete a full race with steering, acceleration, braking, items, collisions, and finish/results flow.
- [ ] Repeat the race and course load to expose leaks, cache issues, and cumulative memory growth.
- [ ] Record console model/revision, firmware, handheld/docked state, clocks, runtime commit, profile version, shader-pack hash, and test date.
- [ ] Record FPS distribution and frame-time percentiles, CPU/GPU time if measurable, resolution, memory high-water, shader failures, logs, and crashes.
- [ ] State unknown metrics as unknown; do not estimate them.
- [ ] Treat one successful run as an initial proof only; repeat for stability.
- [ ] Keep open-world, online play, every cup/course, and full feature coverage as later acceptance goals.

**Acceptance:** one complete offline race from menu to results on stock Switch V1, no crash/OOM, correct controls and useful rendering, with a retained reproducible test report. The 30 FPS target is evaluated from actual frame-time data; it is not implied by a 30 FPS cap.

## Release, documentation and maintenance

- [ ] Keep the top-level status table synchronized with the evidence ledger and this checklist.
- [ ] Add a short research note for every significant subsystem change: design, source provenance, tests, limitations, and next hardware gate.
- [ ] Run `make check-public`, relevant host tests, shader tests, and `make check-cave` when applicable.
- [ ] Keep CI green for the runtime and standalone diagnostics; upload synthetic certification artifacts.
- [ ] Do not publish game dumps, keys, proprietary assets, extracted code, shader binaries, private logs, or local paths.
- [ ] Record third-party source provenance and license obligations before importing code.
- [ ] Do not announce compatibility or publish a playable release until the hardware gameplay acceptance above passes.
- [ ] Publish a release note with exact game version, console/firmware tested, known limitations, and reproducible installation instructions.

## Former work order (archived; not scheduled)

1. Reconcile the growth of mapped lazy memory across the large physical pools in [run twelve](research/boot-12.md). Verify GPU ownership and in-flight reads before changing any backing policy.
2. Resolve GPU map refusals and track substitutions for missing textures and buffers. Keep the original game frame probe and measure free memory and thread usage through the next scene.
3. Validate the 30 experimental HMMA candidates against reference outputs and verify bank 24 bindings on hardware. The 11,581-entry local index alone cannot establish GPU fidelity.
4. Continue toward menu and a complete offline race. Validate the remaining paired Mesh/Task cases and actual game replay when the path reaches them.

Update this document when evidence changes. A checkbox is closed only when its acceptance evidence exists in the repository or in a referenced sanitized hardware report.

## Latest mesh hardware evidence and activation

Physical Switch V1, handheld/title override, no overclock: synthetic 256/256 PASS. See [runtime activation](research/shaders/mesh-runtime-activation.md) for sanitized metrics and narrow opt-in replay wiring; actual MKW ABI, shader pack and mixed replay remain open. No gameplay claim.

## Real mesh shader pack next input

The previous research ZIP identifies all 26 mesh/task keys in the DrivePassShaderDefault BAHS member of Shader/Drive.Nin_Ounce_NVN2.release.sarc.zs. The new [private real-pack workflow](research/shaders/mesh-real-pack.md) retains original group evidence, translates and compiles reviewed tuples, and checks exact pixel-entry provenance. Original archive and main NSO still required; no real tuple or pack built yet.

The original Drive archive has now been inspected: 26/26 expected keys, 30 candidate occurrences, 22 distinct tuples, 16 pixel keys; five program ranges with validated repeated stage-kind patterns. See [real pack](research/shaders/mesh-real-pack.md). Next: private translation, actual linkage/child-limit review and exact pixel compilation, plus original main NSO. No game DKSH or runtime receipt yet.

## Real MKW pack offline build result

Private production pipeline: 42/42 translations, 26/26 binding plans, 22/22 candidate tuples built into a 216,908-byte O2NMSPK1 pack (36 unique modules), all checked by the actual C reader; 36 corrupted module and 22 corrupted pixel checks rejected. Original-game shader binaries stay private. The 16-entry conventional pixel subset is not a complete game pack. The next gate is physical real-shader validation, exact full conventional pixel entry identity, resource/lifetime certification and bounded batching for oversized draws. No activation receipt or gameplay claim. See [real pack](research/shaders/mesh-real-pack.md).

## Native Mesh — Real Geometry Certification

Physical v0.1.1 zero-input smoke: 88/88 PASS, 36/36 digests, image equality, no nonempty geometry. The v0.1.2 diagnostic introduces 1/2/32 rectangle cases with an independent CPU oracle for an original direct mesh/fragment tuple; still awaiting hardware. Other direct and paired nonempty cases, original resource ABI and mixed replay remain open. See [real pack](research/shaders/mesh-real-pack.md).

The second direct rectangle variant is also included, giving 12 nonempty checks over both policies. This is a narrow fixture milestone, not complete real-geometry certification.

Physical first nonempty geometry milestone: original direct tuple passed 1 and 2 rectangles against CPU and raster oracle. Full-capacity case stopped at a diagnostic index-domain mismatch; v0.1.3 corrects the bound without changing production shaders, and adds a regression. Remaining nonempty cases still open.

Physical v0.1.3 passed 100/100 including all 12 nonempty rectangle cases. v0.1.4 adds four remaining direct tuples (24 new nonempty cases) with distinct resources and geometry oracles; physical results pending. Paired nonempty fixtures and actual game resource ABI remain open.

## Physical v0.1.6 — direct geometry fixture milestone certified

Owner-reported stock Switch V1 run completed 124/124: 88/88 zero-input executions and 36/36 nonempty direct fixtures (all six tuples, 1/2/32 quads, both synchronization policies), zero failures, all per-case vertex/primitive/index/selected-channel oracle mismatch counters zero, and zero-input image equality PASS. Both setups verified 36/36 module digests and 16 fragment entries for 22 programs. Disk, Spiral and Wire all passed 6/6 after the fixture-only corrections. Spiral remains coverage-only, textured uses a zero texture, and this is not full original-game visual fidelity. Arena peak 9,568,256 bytes (9.125 MiB), CPU metadata 55,508 bytes under both policies. Mean nonempty GPU ticks 78,817.78 conservative vs 76,860.44 candidate (~2.48% lower in this run, not gameplay FPS). Raw log stays private; SHA-256 eb5eed3915e11e0d9acb2bbef65487194abb4235c77a21c886434cf487854ad3. The v0.1.6 build at b619bad879706c29f1dd42cf3656cb1fff7e8ee2 passed all jobs in Actions run 48547216199. Direct fixture certification is closed at this scope; next gate is nonempty original Task+Mesh fixtures for the 16 paired tuples, then resource ABI, bounded batching and mixed replay. Runtime activation remains disabled by default; no game boot or gameplay claim.


## First Real Boot — private input verification (2026-12-10)

The owner's ExeFS ZIP contains all five expected original modules and main.npdm; independent local checks match five full 32-byte Build IDs and all 15 embedded segment SHA-256 hashes after LZ4 decompression. Six CASP and 58 PACGA confirmed by word-mask scans, consistent with prior classifier/apply evidence. The actual NPDM ID is distinct from our generated title. The full sibling RomFS and Product.180 marker are still missing from this environment, so the strict paired dump preflight remains open. No title generated or executed.

Actual agl SARC supplied and NDSR blocker fixed: bounded opaque data tag 9/a pair. Local reproduction of the patched parser extracts 36 new-to-this-archive unique keys (30 CS, 3 VS, 3 PS), 3 new pairs. Seven BAHS arrays unchanged, 3888 -> 3924 unique keys in this archive; six malformed variants rejected. Full ROMFS deduplication and actual Maxwell compilation remain pending. See [NDSR actual evidence](research/shaders/NDSR-implementation.md). No further mesh-only hardware test needed for first boot. Prepare a verified full private RomFS and the local toolchain, run guarded make mkw-first-boot, stage the packed image, and collect the first real loader log; conventional shader compilation can proceed in parallel. No gameplay claim.


## First Real Boot runtime build and conventional shader experiments (2026-12-10)

- ExeFS-only audit: all five module IDs and 15 segment hashes; total page-aligned mapped image including BSS 85,917,696 bytes (81.9375 MiB), before rewrite stubs/stack/runtime. Switch 2 NPDM ACID at +0x300, main stack 1 MiB, system-resource request 64 MiB, main priority 44/core 0. These are host header measurements, not console resident peak. Added deep preflight and mandatory make guard; 17/17 profile host tests passed (run 48554106334).
- Runtime emits durable boot checkpoints and separates created guest thread from successful svcStartThread. A successful call is not proof of execution at the original entry. Public runtime cross-build and CPU/memory/RomFS/NDSR regressions passed in run 48554287354; public runtime artifact 16409502233 contains NSO/NPDM, hashes and toolchain metadata, not an installable NSP.
- Downloaded and verified public source/compiler artifacts from run 48547216199. Actual portable translator selftests PASS. Patched local extractor blob 04c0939e81140049f4e34ce59284e5d3a92107d8 matches main. Exact extraction CLI on supplied ExeFS main and agl SARC produced 3,964 keys (494 VS, 3,329 PS, 141 CS), 3,836 conventional programs; 36 NDSR keys (30 CS/3 VS/3 PS). The rest of the RomFS remains unavailable here.
- Actual offline NDSR translation 36/36. All six graphics modules compiled; conventional pack writer drops five bank-24 constant bindings, so compilation is not usable graphics certification. Actual 30 CS contain the same generated HMMA.16816 helper and 144/192/240/288 call sites. Three baseline UAM compiles reported 141,056–141,569 temporaries, beyond the 65,472 TGSI guard. Interrupted remaining baseline compiles are not counted as failures or successes.
- One representative 288-call compute: experimental vectorized helper reduces TGSI temporaries from 141,539 to 73,211 (still rejected); lane-relative fixed-eight-iteration loop compiles to valid DKSH (361,984 bytes, 102 GPRs, 2,048 bytes/warp scratch, 16 KiB shared, local size 128). The loop preserves per-component FMA order, original dedicated shared scratch stores and two fences in source; numerical equivalence on GPU and actual Ampere HMMA semantics still require independent tests. Added opt-in strict-fingerprint helper tool and synthetic regressions; default translator, UAM, runtime and production packs unchanged. This candidate is not an activation receipt. Next shader gates: test remaining 29 compute candidates and physical numerical fidelity, trace bank 24 ABI instead of dropping bindings, then full conventional pack with private RomFS. No full game boot or FPS result.

## Physical first boot — 2026-12-10

See [sanitized report](first-boot-2026-12-10.md). Guest execution and initial packed RomFS reads are closed as observed milestones, not full boot-to-menu or gameplay certification. Initial crash triage is the rolling runtime priority.
