# How the three upstream games are made practical

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../../final-status.md).

Source: each games/*/profile.ini, every patches/*.ini filename and associated asm/custom_shaders. These are developer-reported findings in the supplied snapshot, not our tests. Some comments explicitly say unverified on console. Counts below are directive lines, not unique patches or verified changes: Pokopia 12 INI patch files, 466 patch directives, 103 scene_size, 36 code, 10 shader_swap; tennis 8 files, 64 patch, 23 scene_size; Fast Fusion 15 files, 40 patch, 20 scene_size, 25 code. A code directive may contain multiple instructions. Profiles are pinned to their own versions and module IDs; never transplant offsets.

## Pokopia (numeric version 655360)

profile.ini: memory=lazy, 9728 MiB reserved, 64 KiB chunks; engine reserves five arenas totaling 7.8 GiB. 960x540, floor 704x396, texture_size=512. gpu_bind_cache and gpu_tiled_cache disabled per measurements or no benefit. Large save sizes provisioned because control data absent. Runtime texture cap and engine patch both matter.

| File | Mechanism and evidence |
| --- | --- |
| 00-diagnostics.ini | Trap/log/stall probes to localize silent startup failure, L2 barrier A/B (no difference measured, keep on), flatten ordered dither to reduce flicker. |
| 10-texture-cap.ini | Engine texture loader cap forces log2 128 on mipmapped textures in two paths; resource properties previously override callers. Without this developer reports OOM between menu and world. Separate from profile's runtime 512 cap. |
| 20-dynamic-resolution.ini | Feed FPS-derived budget to game's controller; target 90% headroom (unverified); accelerate downward adjustment from ~38 to ~6 slow frames, slower recovery ~19 fast frames, larger drops for excessive GPU time. Model checked in Unicorn, not a guarantee of hardware performance. |
| 30-render-size.ini | Patch render tables and getters, constrain 1920x1080 scene targets, preserve other target sizes (720x720 preview broke when indiscriminately scaled). Track UI/render-target and tone-map dimensions together. |
| 35-shadow-map.ini | Scale both size tables for allocation and cascade setup; off default. Two cascades cost ~3.8–5 ms draws and ~0.9 ms clears in diagnostic report. |
| 36-shadow-distance.ini | Scale cascade endpoints and splits at actual consumers, not repeatedly at writes; default half. Earlier writer patch never ran in play. |
| 40-upscaling.ini | Replace expensive EASU with simple stretch, optionally retain game's RCAS; default bilinear+sharpen. Reported EASU 5.3 ms, RCAS 1.4 ms at 720p. |
| 50-save-layout-hash.ini | NEON hash 16 bytes/step; original hash largely caused 0.3–1.8 s save freezes; report 20,000 randomized Unicorn checks including end of mapped memory. |
| 60-map-summary.ini | Skip work only when both weights zero, preserve arithmetic/store order; 18,000 random Unicorn cases, zero mismatches per comment. |
| 75-ambient-occlusion.ini | Neutral-value 1 replacements for AO and both blur passes, same bindings; default off. Three original pass times 1.2+0.27+0.63 ms. Replacement tested on console in busy daylight. |
| 76-exposure-histogram.ini | Aggregate per-bin/per-warp integer counts instead of serial shared atomics per pixel. Unverified on console. |
| 80-audio.ini / asm/80-audio.s | Reduce dependency chain in mono filter, parallelize multichannel via NEON; mono can differ in last bit, multi preserves operation order. Removing filters entirely saved ~1.5 ms CPU/frame but no frame time, so not used. |

Lessons: virtual reservation is not physical allocation; enforce the actual engine texture policy, don't scale UI or previews accidentally; prove that disabled effects return neutral data and prove CPU micro-optimizations preserve semantics. Optimize save hitch only if MKW measurements warrant it.

## Mario Tennis Fever (1.1.1, numeric 327680)

profile.ini pins dynamic nro0 ID, uses lazy memory, 960x540/floor 704x396/512 textures. Last trial tower level OOM with ~770 MiB of 2048x2048 chains; 512 top mip area is 1/16 at same format. Default save sizes provisioned. Dynamic module capture matters for offline shaders and patch addresses.

| File | Mechanism and evidence |
| --- | --- |
| 00-diagnostics.ini | Controller probes and bind-cache A/B alternating 600-frame summaries. |
| 10-render-size.ini | Replace 2560x1440 allocations where only 1280x720 corner used (some changes unverified); shrink menu movie layers (up to 22 live, ~330 MiB), keep reported logical projection size. Console census confirmed no large layers after patch and verified projection read. |
| 20-shadow.ini | 7168x7168 Z24X8 with four mips ~260 MiB; default 896. Half saves ~195 MiB; 896 estimated ~256 MiB saved. Off reproduces actual teardown state; developer console check showed scenery shadows gone with no missing variant; cloud shadows separate. |
| 30-near-shadow.ini | 1024 four-layer depth map redrawn each frame; two passes ~10 ms of 35 ms frame. 512 measured ~30 ms/frame, off ~24 ms with far shadows intact; 768 not run. Default off, preserve neutral cleared map. |
| 40-anti-aliasing.ini | Keep game's FXAA through dynamic resize rather than lost below 90% resolution; forced FXAA default. |
| 50-dynamic-resolution.ini | Feed GPU time to game's controller (otherwise half-rate flag fixes load at 80), use hysteresis and explicit floor. Marked unverified. |
| 60-upscaling.ini | UI remains 720p; scene scaled; default bilinear+sharpen. |
| 70-present-gate.ini | Preserve 60 Hz logic, display 1 in k up to 2; keep submits for hidden frames and retain state, copies, synchronization and selected compute (glyph cache, morph, etc.). Guards prevent stale blur state and wrong UI buffer flip. |

Lessons: a 30 FPS cap alone can halve game speed; use the game's own 30 mode where available, or gate presentation only with proven lifetime rules. Do not suppress every GPU job on hidden frames. Engine shadow teardown is safer than arbitrary null texture substitution.

## Fast Fusion (numeric 262144)

profile.ini: 960x540, floor 704x396, texture_size=512. First race start OOM; ~1 GB textures in CPU-writable pools, so runtime texture cap also needed there. Racing game is a relevant workload comparison, not the same engine as MKW.

| File | Mechanism |
| --- | --- |
| 00-diagnostics.ini | Probes and stall dumps for actual engine behavior. |
| 10-render-size.ini | Patch framebuffer, color/depth/window sizes, default script camera targets; scene framebuffer verified, other parts unverified. |
| 11-camera-scale.ini | Per-camera scene scale with live dimensions, retain non-DLSS cameras at picture size. |
| 12-script-buffers.ini | Script-level fixed render buffer dimensions must match actual camera targets. |
| 20-shadow.ini | Large map options from 8192 to 512 or off; default off. |
| 30-effects.ini | AO and screen reflections off by default; motion blur remains game choice. |
| 31-lod.ini | Lower geometry LOD default. |
| 32-volumetric-fog.ini | Lower volumetric fog default. |
| 33-filtering.ini | Cap anisotropy to 1 by default (unverified). |
| 34-dlss-motion.ini | Skip unused motion-vector pass after inspecting consumers and register state; unverified. |
| 35-light-probes.ini | Indirect lighting half resolution default. |
| 36-anti-aliasing.ini | FXAA on DLSS replacement input, forced by default, unverified in file. |
| 37-jitter.ini | Disable temporal camera jitter because runtime spatial upscale has no history; preserve unrelated LOD bias and metadata; unverified on hardware. |
| 40-present-gate.ini | Game timer/present gate cave, bounded max2. |
| 60-upscaling.ini | Keep UI at 720p and use filtered copy or spatial upscaler for scene, default bilinear+sharpen. |

Lessons: identify actual 3D target sizes, camera-specific paths and all consumers. Remove passes only when there is a proven neutral result or no consumer. The v0.1.2 dFdy shader compiler fix resolved terrain rendering error; do not misdiagnose such visual errors as insufficient hardware. Use Fast Fusion as regression reference for race-start memory pressure, not to claim MKW FPS.

## Cross-game conclusion

All three share 960x540, floor 704x396, runtime 512 texture cap and spatial sharpening default in snapshot. This is not proof every title runs at 30 FPS. Pokopia/Tennis use lazy heap; Fast Fusion profile does not explicitly enable it. Their real optimizations mix engine-specific patches, runtime memory, offline shader translation, effects reductions, timing and diagnostics. Keep every upstream profile intact for comparison.
