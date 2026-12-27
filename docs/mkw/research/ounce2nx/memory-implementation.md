# Hybrid memory implementation — 2026-12-07

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../../final-status.md).

Approved design: existing lazy heap + sparse GPU + reduced asset residency + safe reclaim + streaming. This change implements the initial generic foundations, not a complete MKW port.

- New optional profile memory = lazy_required, lazy_heap_mib = 9728, lazy_chunk_kib = 64. Required mode refuses boot when setup fails or its memory settings are invalid. Existing lazy and real modes unchanged. Do not activate a game profile with fabricated identity.
- Raw kernel memory total/used/free and system resource used/total at existing boot checkpoints, after RomFS, after heap setup, at game entry, periodic supervisor report (5 s), final. Reject failed queries and inconsistent values instead of underflowing. Sampled peak/minimum are not exact between samples. The reclaim loop has its own higher-frequency low-water sampling. Do not add virtual GPU aliases to kernel used memory.
- Existing chunk counter is explicitly labeled an upper bound in lazy status and final summary. No change to guest-facing virtual GetInfo semantics, reclaim, fault assembly or physical mapping; finer page accounting remains a possible improvement only if demonstrated to affect actual guest behavior.
- Existing NVN virtual pool self-test checks page mapping, remapping, GPU readback and depth storage kind. A failing test may select a limited physical-pool alias fallback; examine the verdict on console before trying to run MKW terrain. No new claim of sparse support beyond existing code.
- Actual terrain tile budget, mip/LOD policy, renderer allocation and scratch patches require matching 1.8.0 module data and evidence. Use existing packed RomFS read-only streaming, not SD swap. Do not evict arbitrary live buffers or disable GPU synchronization.
- Host Linux cc test: 4 config cases passed; source hashes config.c 5ede14eec96142fb855726a4fc01bc3ef3600d56 and config.h b375aec4b401bd21c7a9e67cccad2d37a332c898. Reproduce with bash tests/memory/run.sh. Switch runtime changes not cross-compiled or exercised; prior packed RomFS hardware validation also pending.

## Initial profile defaults (only after verifying dump)

```ini
memory = lazy_required
lazy_heap_mib = 9728
lazy_chunk_kib = 64
render = 704x396
dynamic_floor = 576x324
texture_size = 512
```

Disable video capture in settings. Render and texture settings only affect paths actually supported by the engine; a 512 cap does not trim virtual terrain. Use genuine 30 FPS game timing, not merely a presentation cap. Start with stock clocks. No new heap or swap implementation. P03/P04 remain open until physical high-water, sparse mapping and actual race data are collected.

## Actual hardware result — 2026-12-10

The required 9,728 MiB virtual reservation with 64 KiB chunks succeeded. Fault/resume, commit/release, reclaim and own-memory reclaim tests passed. Sampled kernel used/free MiB: 129/3155 before load, 217/3067 after module mapping and heap setup, 273/3011 at guest entry, 288/2996 at stop (3,285 MiB reported total). Guest requested 8,170 MiB heap; 249 chunks, about 15 MiB upper-bound coverage at stop. Runtime heap high-water 41,604 KiB; final kernel system resource 356/32,768 KiB. These are early-run samples, not gameplay fit or exact instantaneous peaks. Sparse GPU pool and GPU readback self-tests passed; terrain, shader residency and racing workload remain untested. See [physical report](../../first-boot-2026-12-10.md).
