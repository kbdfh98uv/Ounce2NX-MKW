# Mario Kart World 1.8.0 development

## Current status (2026-12-07)

Baseline: upstream Ounce2NX v0.1.3, commit 77a4656. No verified MKW module inventory, active profile, boot log, shader pack or hardware gameplay result. The first blocker is identifying the exact local dump and generating an appropriately version-locked profile. The repository currently has only the three upstream game profiles.

Deadline target: one complete playable race by 2026-12-13 23:59 America/Montevideo. No promise of completion. Keep a single rolling blocker rather than a numbered roadmap.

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

Read the [reference research and integration map](research/README.md) before implementation. The supplied snapshots establish reference IDs for 1.8.0, not local dump verification. The study also identifies shader, sparse memory, timing and SDK 21 risks.

## Reference sources

- [Ounce2NX](https://github.com/traumzip/Ounce2NX): primary upstream.
- [mkw-recomp](https://github.com/adriadam10/mkw-recomp): game-specific behavior and version-related research; verify matching build before using offsets.
- [nxnative](https://github.com/seedds/nxnative): ARM64, graphics and SDK research. Host-specific implementations are not drop-in Switch 1 fixes.
- [Switch2RECOMP](https://github.com/SwitchRECOMP-Dev/Switch2RECOMP): selective instruction/ABI research, not a replacement runtime.
- OpenCode and Ghidra: local analysis tools, not assumed available in CI or in remote chat.

Check each reference's current license and exact revision before importing anything. No external code has been integrated by the organizational or research commits.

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
| Exact version and module build IDs | Pending local dump |
| Runtime and shader tools build | Not tested in this fork |
| Shader extraction/translation | Not tested for MKW |
| Boot/menu/race on Switch V1 | Not tested |
| Memory and FPS | Not measured |

Update the ledger with actual results, not estimated completion percentages. Current next action: obtain verified metadata and generate the real profile.
