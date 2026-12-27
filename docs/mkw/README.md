# Mario Kart World 1.8.0 development

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](final-status.md).

## Physical boot status — final summary

The later [22 December memory report](https://github.com/kbdfh98uv/Ounce2NX-MKW/blob/e9734ec7ae29da9b727db8ec9f679a2b2402acfb/docs/mkw/research/memoria-2026-12-22.md) on `windows-native-support` records five console logs. In the final run the owner reported seeing the loading screen; the log recorded 272 presentations, approximately 287 MiB of free process memory, and a graphics-driver memory failure. That is not proof of the menu, a playable race, stable performance or correct rendering. Subsequent experimental changes on that branch were not tested on physical hardware; they were not merged into `main`.

For the branch-specific portable history, see the [Windows-native integration report](https://github.com/kbdfh98uv/Ounce2NX-MKW/blob/e9734ec7ae29da9b727db8ec9f679a2b2402acfb/docs/mkw/windows-native-integration.md). The [final project status](final-status.md) distinguishes branch evidence from the main snapshot. No follow-up experiment is scheduled.

**[Arranque doce en Switch V1](research/boot-12.md).** Se confirmó el primer fotograma del juego. La textura inicial tuvo 532 de 576 muestras con color distinto de negro y hubo al menos 256 presentaciones. La consola agotó la memoria después de presentar imágenes. Siguen sin confirmarse el menú y la carrera.

### Ejecuciones anteriores

**[Arranque once y candidato para el doce](research/boot-11.md).** En la Switch V1 se registraron 2.049 dibujos antes del acceso nulo de la cámara USB. El registro no confirma un fotograma presentado por el juego. El nuevo par de NSP y game.ini requiere 23 parches y 205 palabras auxiliares. Se conservan las seis partes de RomFS y los shaders.

**[Décimo arranque físico y candidato para el once](research/boot-10.md).** La consola montó las seis partes de la RomFS y abrió el índice de 11.581 shaders. Registró 63 dibujos y cero errores de creación de hilos. Se agotó la memoria durante la inicialización. En esa ejecución quedó pendiente confirmar el primer fotograma del juego. El perfil nuevo cambia la salida a 1280×720 y ajusta cuándo se asigna la memoria gráfica.

[Combined shader inventory for 917504 (Spanish)](research/inventario-11581.md) records 11,551 packed keys out of 11,581 with the [experimental address map](research/shaders/ventanas-y-mesh.md). All 9,595 graphics combinations are present. The [30 NDSR candidates](research/shaders/ndsr-hmma-validation.md) remain separate, so the complete inventory check still fails. [JIS1](research/shaders/jis1-pool.md) retains its GPU texture lookup. Mesh replay remains disabled.

[Upstream 0.1.5 review and test evidence (Spanish)](research/upstream-015.md) covers the partial merge, MKW's all-stage program mask, the linked ARM64 binder, pack reads and watchdog logging. The six logical lanes, three application CPUs and boot profile remain unchanged.

[Verificación previa al décimo arranque en español](research/arranque-10-verificacion.md) · Pruebas, resultados del paquete y límites de la verificación.

See the [tenth boot readiness review](research/tenth-boot-readiness.md) for the verified runtime, negative tests, transfer checks and remaining limits.

The launcher now refuses duplicate title folders and checks the selected module build IDs and effective patch instructions before mapping. The supervisor records observed kernel thread usage during creation bursts. The [SD checks and sampling limits](research/tenth-boot-readiness.md#checks-on-the-selected-sd-files) distinguish these diagnostics from physical boot evidence.

**Physical guest execution achieved.** Owner-provided local preflight, transfer transcript and console log establish five verified NSOs / 15 segment hashes, successful NSP generation and install, a 23,500,548,960-byte packed RomFS (six SHA-256-verified parts), runtime instruction/lazy-memory/GPU self-tests, original RTLD execution (first QueryMemory SVC), original MAIN initialization, guest RomFS reads, and NVN device initialization. See [first physical boot report](first-boot-2026-12-10.md).

The second Switch V1 run confirmed NVN2 `231.39` and passed the previous abort at `main+0x69c020`. It opened the swapchain and initialized more than 28,000 textures. An initialization worker then blocked on the Switch 2 GameChat service while MAIN waited. The runtime now supplies an offline GameChat state with a real SDK event and zeroed camera images. See the [second physical boot and stall analysis](second-boot-2026-12-10.md) and the [NSP-only update commands](../../games/mario-kart-world/README.md#update-an-existing-installation).

The third physical run (build `7acccdaae9eb3f2c`) reached offline GameChat initialization without the previous blocked service lookup. It loaded the 3,893-entry private shader pack, created queue 5 and then aborted when native camera image initialization rejected a handle. The matching SDK disassembly establishes that the runtime reversed the native-image builder's handle and format fields. Corrected layout and a synthetic regression are in the next source revision; the next console probe must certify the correction. See [third physical boot and ABI analysis](third-boot-2026-12-10.md).

The fourth physical run (`cc7d76e91f9d65fa`) confirmed native camera image resolution and real zeroed Maxwell storage. The next abort is in SDK `nn::gs::sdk::CheckGraphicsSystemInitialized`, reached by the optional USB camera context setup. The version-specific offline camera profile now omits that unsupported context and constructs the camera notification event through the real SDK local-event constructor, keeping its failure path. See [fourth physical boot and profile correction](fourth-boot-2026-12-10.md). Hardware validation is pending; the installed runtime can be reused with an updated game.ini.

The fifth physical run (runtime build `87f34353c26398c6`) applied all eight camera patches and later stopped at `MAIN+0x8241c` with an address of `0x4`. The instruction loads from `[x8,#4]`; the preceding instructions form `x8` from the base in `x9` and a selected index. Both the base and the selected offset were zero. The matching 1.8.0 call index places a call to `MAIN+0x80bc0` at `+0x823f0`. The physical-pool interval in the registers matches the last initialized pool (1346). The writer of `x9` still needs verification from the exact MAIN instruction window. No guest draw or game frame was observed.

Pools 527 and 529 received zero-length requests after the sparse tile query returned zero tiled levels. The new runtime calculates the tiled levels, uses the same geometry for Maxwell storage and descriptors, and keeps separate virtual ranges for each image page kind through mapping and unmapping. The Switch V1 GPU page granularity remains 64 KiB. The sixth run should check for real pages mapped in those pools, the early-image virtual pool readback, the real VI event, and the first guest draw followed by a present. The connection between sparse initialization and the CPU abort remains unverified.

The sixth physical run (runtime build `ac5b5be192cbde58`) passed virtual pool GPU readback and reached nonempty sparse mappings. No old VSync error or MAIN data abort was logged before a different failure: a sparse image alias allocation for pool 1779 returned Result `0x235c`, repeated handle allocations returned the same Result, then nvservices aborted. The previous title's save data was retained; no causal link is established. The next source revision latches this explicit failure before retrying, parks the GPU service loop and shares handles only for exact physical intervals across live virtual mappings (last reference closes the handle). It keeps 24 MiB of driver transfer memory and separate image page-kind ranges. Savings and panic prevention require hardware certification; no guest frame is certified.

The seventh physical run (runtime build `ee4e3947b458e234`) confirmed at least 4096 reused physical handles and reached 2126 initialized pool slots without the previous `0x235c` or nvservices panic. It then hit the real application thread resource limit (96 at game entry, `CreateThread` returned `0x10801`) and produced a normal stop report. The final sample was 3194 MiB used / 90 MiB free, with two reclaim passes stopped by `0xfa01` and zero bytes returned. The next revision requests the OS thread boost before closing sm, tracks unstarted threads, checks the pause census again, starts reclaim earlier, and enables resident-only 256 KiB small-pool sharing. Hardware success is not yet established; no guest frame is certified. See [fork integration notes](research/fork-resource-integration.md).

The eighth run still hit the 96-thread limit (`CreateThread` returned `0x10801`) after a successful boost request. Seven reclaim passes recovered 46 MiB. The last sample was 3144 MiB used and 140 MiB free. The generated profile omitted `gpu_pool_share_kib`. [Eighth run](research/fork-resource-integration.md#eighth-physical-result-and-ninth-probe)

**Run nine regressed.** Commit `97a182a`, runtime `bd83b2c61634b451`, aborted at MAIN+0x5d01c4 with 447 MiB used. A fixed 0x3e descriptor selected five lanes while the global three-core patch populated only two slots. The original instruction replay reproduces the null at index 2. No actual guest frame was observed.

**Run ten candidate.** The [worker analysis and tests](research/native-core-budget.md) cover the restored global topology, changes to three constructor calls, job affinity and completion events, plus the independent GPU window comparison. The corrected replay initializes and notifies all five workers. The [caller migration replay](research/native-core-budget.md#caller-migration-during-one-batch) also found a potential stop of an active worker during a join. The new plan keeps the batch identity consistent through both caller paths. The [pending queue tests](research/native-core-budget.md#pending-jobs-when-lanes-share-a-worker) reproduced the loss of 18 out of 27 tasks at `51f9a8c`. The first revision completed all 27 but stalled at 65 of 66 deliveries. [Batch-sized queues](research/native-core-budget.md#queue-capacity-from-the-owners-batch) completed all 4,800 callbacks under a forced single-destination burst, with 4,799 queued before the worker ran. Kernel thread headroom, hardware scheduling and rendering remain open. Use the [runtime and matching game.ini together](../../games/mario-kart-world/README.md#update-an-existing-installation).

**PR #1 integration for run ten.** The [port review and private test results](research/pr1-menu-integration.md) cover the 1.0.0 menu report, command storage lifetime, GPU visibility, decoder budget, the corrected compiler and optional offline memory reductions. All 40 shaders embedded in the 1.8.0 MAIN compiled. The full RomFS shader set and a genuine frame still require evidence. The [profile instructions](../../games/mario-kart-world/README.md#update-an-existing-installation) separate runtime installation, shader rebuilding and optional image preparation.

**Additional graphics checks for run ten.** The [deferred handle replay](research/nvn-deferred-handles.md) now retains conventional texture and image bindings at submission. The [compute constant audit](research/compute-constants.md) reproduced stale grid counts and a skipped indirect copy in the previous runtime. Per-queue storage and ordered writes passed host tests. The same worker profile and shader compiler apply. A guest image on the console remains unconfirmed.

The [SDK 21 video check](research/sdk21-native-video.md) verified all 77 matching decoder entry points in the original 917504 modules. The linked ARM64 decoder produced the expected pixels for synthetic VP9 inputs. Released buffers and empty end-of-stream events no longer request GPU uploads. Actual in-game playback remains unverified.

The independent standalone Direct Mesh harness passed 124/124 cases on Switch V1; 16 paired nonempty Task+Mesh tuples remain pending. This does not certify game Mesh replay. Follow the [first-boot commands](../../games/mario-kart-world/README.md#first-real-boot-guarded-experimental-loader-probe) and [remaining work](remaining-work.md).

## Initial status snapshot (2026-12-08; historical, superseded above)

Upstream baseline: Ounce2NX v0.1.3, commit 77a4656. Fork implementations include packed RomFS, mandatory lazy mode and kernel telemetry, BAHS/NDSR extraction work, native CASP lowering and PACGA compatibility lowering. The actual five local NSOs are reported to pass the current C classifier and host apply with zero recognized unsupported instructions; see [PACGA evidence](research/pacga.md).

**Profile identity:** a versioned profile now exists in games/mario-kart-world/. The shared profile.ini has a generated Ounce2NX title ID; versions/917504/version.ini pins all five full 32-byte NSO Build IDs for Mario Kart World 1.8.0. The IDs were transcribed from the [sanitized local inventory](research/local-inventory-180.md), which is a report from the owner's local analysis rather than a new scan performed here. The dump's source directory was named base, so the profile records 917504 explicitly rather than inferring the version from the directory name.

**Automated checks:** [MKW profile identity CI](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/48183542745) passed public-tree validation and six synthetic host tests. The [Mesh certification workflow](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/48181454933) also passed and published its standalone synthetic Switch NRO artifact. Neither result is a test of the original MKW dump or a physical-console run.

The immediate profile gate is to run scripts/verify_mkw_identity.py against the owner's actual matching ExeFS and sibling RomFS. The next broader game blocker remains validating the integrated NDSR reader against the actual package. No MKW shader pack, game boot, menu, race, memory-fit or FPS result on Switch V1 has been demonstrated. The first gameplay milestone remains one complete offline race on stock Switch V1; 30 FPS is a target, not a measured result. See the [consolidated remaining-work checklist](remaining-work.md) for evidence-based acceptance criteria.

## Where work belongs

| Location | Responsibility |
| --- | --- |
| games/mario-kart-world/ | MKW-only profile, verified patches, cave assembly and original replacement shaders as needed |
| src/game/ | Installed title entry point; game-neutral |
| src/runtime/boot.c, loader.c, layout.c, rewrite.c | Boot, load, mappings, Cortex-A57 rewrites |
| src/runtime/ipc.c, iface.c, gate.c, s2only.c | Horizon services, SVC and SDK compatibility |
| src/runtime/commit_boot.c, reclaim.c, zerofill.c | Lazy commitment and reclaim |
| src/runtime/nvn.c, nvn_dk.c, nvn_vpool.c | NVN recording, deko3d execution, GPU virtual pools |
| src/common/ and include/o2n/ | Portable parsing, memory tracking, NVN formats and shared interfaces |
| tools/shaders/ | Offline extraction, translation, compilation and packaging |
| tools/host/ | NUP and host-side game asset tools |
| scripts/ | Existing profile, build and transfer commands |
| docs/mkw/ | Small sanitized research notes and reproducible evidence |
| private/ (ignored) | Local dump analysis, raw logs and temporary working data |

Do not move upstream folders or add empty runtime modules. Only create profile subdirectories when they contain reviewed code.

## Reference study

Read the [reference research and integration map](research/README.md) before implementation. The supplied snapshots establish reference IDs; the later local report matches those IDs. The study also identifies shader, sparse memory, timing and SDK 21 risks.

## Reference sources

- [Ounce2NX](https://github.com/traumzip/Ounce2NX): primary upstream.
- [mkw-recomp](https://github.com/adriadam10/mkw-recomp): game-specific behavior and version-related research; verify matching build before using offsets.
- [nxnative](https://github.com/seedds/nxnative): ARM64, graphics and SDK research. Host-specific implementations are not drop-in Switch 1 fixes.
- [Switch2RECOMP](https://github.com/SwitchRECOMP-Dev/Switch2RECOMP): selective instruction/ABI research, not a replacement runtime.
- OpenCode and Ghidra: local analysis tools, not assumed available in CI or in remote chat.

Check each reference's current license and exact revision before importing anything. The BAHS reader subsequently adapted MIT-licensed nxnative code with attribution; see the [implementation notes](research/shaders/BAHS-implementation.md).

## Local handoff: first useful experiment

Use Linux or WSL2, with tools described in [building](../building.md). If the NUP is the starting point, inspect it using `python3 -I tools/host/o2n_nup.py info <game>.nup`, then select the confirmed update using the documented extract command in [usage](../usage.md). For an existing ExeFS/RomFS pair, avoid duplicate extraction.

The repository already contains a versioned profile identity. Do not run pack-game.py new again: it would create a different Ounce2NX title ID, and an existing title ID must remain stable once installed.

Copy the local template and set the ExeFS path. This file is ignored and must not be committed:

~~~bash
cp games/local.ini.template games/mario-kart-world/local.ini
~~~

Then run the identity verifier with the exact ExeFS path; its sibling romfs/ directory is checked too:

~~~bash
python3 -I scripts/verify_mkw_identity.py /absolute/path/to/exefs
~~~

The verifier checks profile version 917504, the five full NSO Build IDs, the main.npdm program ID and the Product.180 RomFS marker. It deliberately ignores the directory's human-readable name, including base. The six CI tests use synthetic fixtures; only a run against the original local dump can close this gate.

Keep local.ini ignored. Do not add game-specific patches until their module ID, offset, original instruction, replacement, provenance and test evidence are reviewed. No proprietary assets, dump files, raw executable code or private paths belong in the public tree.

Next, use the existing build, shader extraction/build and transfer workflow in [usage](../usage.md) once a valid profile is available. A missing shader pack can mean no graphics even when the executable starts. Start the offline shader investigation early; prioritize compilation failures and essential render paths. Collect the first boot failure and iterate from that evidence. Do not assume all NVN2 operations are supported.

## Hardware acceptance

Switch V1, 4 GB physical memory, stock clocks first; record actual available application memory. Overclock is optional and must be reported separately. Try low render resolution (upstream supports 704x396, 576x324 and 448x252), texture caps and 30 FPS only when settings actually affect the game. A race must start, accept steering/acceleration, render useful gameplay, play through to results and avoid a crash or OOM. Report FPS, frametime, peak committed CPU/GPU memory if measurable, resolution, clocks, runtime commit and shader status. Repeat at least once if time permits. Missing telemetry is explicitly unknown. Open-world and full mode coverage are follow-up work.

## Initial evidence ledger (2026-12-08; historical, see current report above)

| Item | Status |
| --- | --- |
| Exact version and module build IDs | Versioned 1.8.0 profile and five full IDs committed; synthetic verifier CI passes; actual dump check pending |
| Packed RomFS | Implemented, portable tests reported; console validation pending |
| Mandatory lazy heap and telemetry | Implemented, host parser tests reported; game-specific memory work incomplete |
| BAHS and all-stage census | Implemented, nine local tests passed; 11,565 unique keys inventoried; NDSR reader implemented, real package validation pending |
| CASP | Implemented, host model tests reported; real A57 concurrency pending |
| SDK PACGA | 58 sites translated; actual five NSOs passed current C scan/apply on host; hardware and context semantics pending |
| Full runtime Switch cross-build | Passed in the follow-up CI workflow at `4b57363`; console execution pending |
| Standalone Mesh certification NRO | Follow-up CI built and uploaded the synthetic NRO; physical Switch test pending |
| Actual MKW shader compilation | Not tested |
| Boot/menu/race on Switch V1 | Not tested |
| Memory and FPS | Not measured |

See the [remaining-work checklist](remaining-work.md), [fork change history](changelog.md), [research library](research/README.md) and the [public status table](../../README.md#project-status). Update evidence with actual results, not estimated completion percentages.

Mesh/task follow-up: [Meshlet Native Compatibility](research/shaders/Meshlet-Native-Compatibility.md) has a tested host planner, compaction oracle, GLSL prototype and targeted capture. No mesh rendering or GPU compilation yet.

## Mesh hardware certification handoff

A standalone synthetic Maxwell diagnostic now links the production mesh encoder and arena. See [build/run and evidence](research/shaders/mesh-hardware-certification.md). It does not change the rolling game boot blocker, enable NVN mesh replay, or establish hardware compatibility. The [Switch cross-build](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/48181454933) passed and uploaded an artifact; the later standalone Direct Mesh physical result is 124/124; paired nonempty cases and game activation remain pending.

## Real MKW mesh pack handoff

[Targeted real-pack workflow](research/shaders/mesh-real-pack.md): retains original BAHS variation evidence and checks exact pixel compilation provenance. Owner's census points to one Drive shader archive; the later private offline pack has been built, but full conventional coverage, physical shader validation and activation remain pending.
