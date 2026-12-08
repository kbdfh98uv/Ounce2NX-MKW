# Mario Kart World 1.8.0 development

## Current status (2026-12-08)

Upstream baseline: Ounce2NX v0.1.3, commit 77a4656. Fork implementations include packed RomFS, mandatory lazy mode and kernel telemetry, BAHS/NDSR extraction work, native CASP lowering, and PACGA compatibility lowering. The actual five local NSOs passed the current C classifier and host apply with zero recognized unsupported instructions; see [PACGA evidence](research/pacga.md). **CI update:** commit `2ae0a5a` built the patched UAM and complete Switch game runtime (`o2n-game.nso`/`.npdm`), but its standalone Mesh certification build exposed a helper-name collision with libnx's `u32` typedef. The helper is now renamed to `read_le32` in commit [`4b57363`](https://github.com/kbdfh98uv/Ounce2NX-MKW/commit/4b57363c133316d8f3ef35105305d8774cd2ca6e). The follow-up workflow is [running](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/48181454933); NRO build success is not yet confirmed. This remains a cross-build check, not a console boot. No active MKW profile yet. The local report matches all four reference NSO prefixes and the RomFS version marker; see [local inventory](research/local-inventory-180.md).

The `u32` helper-name collision is fixed in commit `4b57363`; the follow-up CI run must still confirm the standalone NRO build. The rolling game blocker remains validating the integrated NDSR reader against the actual package and preparing the verified profile. The PACGA CPU scan blocker has been removed; execution and context-switch validation remain pending. First gameplay milestone: a complete playable race on stock Switch V1. 30 FPS is a target only. See the [consolidated remaining-work checklist](remaining-work.md) for subsystem tasks and evidence-based acceptance criteria. Keep a single rolling game blocker rather than treating the checklist as a sequence of artificial phases.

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

Use the exact version directory emitted by the tool; do not substitute the human-readable version for the numeric update identifier. Locally generate a candidate profile:

```bash
python3 -I scripts/pack-game.py new <dump>/updates/<numeric-version>/exefs "Mario Kart World" mario-kart-world
```

Verified against scripts/pack-game.py: the generator accepts an existing directory as long as profile.ini does not exist. It creates patches/ and local.ini, generates a fresh application title ID, and derives the numeric version from the /updates/<number>/exefs path (otherwise it uses 0). It does not write module_id entries. Add the verified module IDs manually before committing or applying patches. Never regenerate an existing verified profile; retain the title ID to preserve saves.

Record sanitized module names and NSO build IDs, exact version and tool revision; verify matching ExeFS and RomFS. Keep local.ini ignored. Compare with the reference projects using function signatures and original instruction checks, not guessed addresses. OpenCode can produce this inventory locally; review any generated analysis before use.

Next, use the existing build, shader extraction/build and transfer workflow in [usage](../usage.md) once a valid profile is available. A missing shader pack can mean no graphics even when the executable starts. Start the offline shader investigation early; prioritize compilation failures and essential render paths. Collect the first boot failure and iterate from that evidence. Do not assume all NVN2 operations are supported.

## Hardware acceptance

Switch V1, 4 GB physical memory, stock clocks first; record actual available application memory. Overclock is optional and must be reported separately. Try low render resolution (upstream supports 704x396, 576x324 and 448x252), texture caps and 30 FPS only when settings actually affect the game. A race must start, accept steering/acceleration, render useful gameplay, play through to results and avoid a crash or OOM. Report FPS, frametime, peak committed CPU/GPU memory if measurable, resolution, clocks, runtime commit and shader status. Repeat at least once if time permits. Missing telemetry is explicitly unknown. Open-world and full mode coverage are follow-up work.

## Evidence ledger

| Item | Status |
| --- | --- |
| Exact version and module build IDs | Local report matches 1.8.0 reference; profile not active |
| Packed RomFS | Implemented, portable tests reported; console validation pending |
| Mandatory lazy heap and telemetry | Implemented, host parser tests reported; game-specific memory work incomplete |
| BAHS and all-stage census | Implemented, nine local tests passed; 11,565 unique keys inventoried; NDSR reader implemented, real package validation pending |
| CASP | Implemented, host model tests reported; real A57 concurrency pending |
| SDK PACGA | 58 sites translated; actual five NSOs passed current C scan/apply on host; hardware and context semantics pending |
| Full runtime Switch cross-build | Passed in CI on `2ae0a5a`; console execution pending |
| Standalone Mesh certification NRO | Helper collision fixed in `4b57363`; follow-up CI build pending |\n| Actual MKW shader compilation | Not tested |
| Boot/menu/race on Switch V1 | Not tested |
| Memory and FPS | Not measured |

See the [remaining-work checklist](remaining-work.md), [fork change history](changelog.md), [research library](research/README.md) and the [public status table](../../README.md#project-status). Update evidence with actual results, not estimated completion percentages.

Mesh/task follow-up: [Meshlet Native Compatibility](research/shaders/Meshlet-Native-Compatibility.md) has a tested host planner, compaction oracle, GLSL prototype and targeted capture. No mesh rendering or GPU compilation yet.

## Mesh hardware certification handoff

A standalone synthetic Maxwell diagnostic now links the production mesh encoder and arena. See [build/run and evidence](research/shaders/mesh-hardware-certification.md). It does not change the rolling game boot blocker, enable NVN mesh replay, or establish hardware compatibility. Actual cross-build and Switch run remain pending.
