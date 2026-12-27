# Native Mesh Synchronization Optimization

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../../final-status.md).

Implementation: [e957955](https://github.com/kbdfh98uv/Ounce2NX-MKW/commit/e957955359a1ef9689e02497b4c4ea21fe668905). Target is Switch V1 / Tegra X1 / Maxwell, not Switch 2. Ounce-devkit is a Switch 2 reference only. The real NVN mesh draw path is still disabled.

## Driver evidence and dependency graph

Supplied Deko3D `include/deko3d.h` describes Primitives as completing previous primitives and compute jobs, Full as completing all preceding commands with command-list prefetch disabled. In `source/maxwell/gpu_base.cpp`, Primitives emits 3D WaitForIdle; Full emits GPFIFO SetReference, splits, and signs off with AutoKick|NoPrefetch. Indirect dispatch/draw parameters are GPFIFO entries: shader-memory visibility alone does not establish safe command-processor fetch ordering. Shader invalidation includes instruction/global/constant caches; L2 emits L2FlushDirty and L2SysmemInvalidate. No proof to omit those invalidations yet.

| Edge | Hazard | Default | Opt-in candidate |
| --- | --- | --- | --- |
| Entry | Prior arena readers / guest ordering | Full | Primitives only if all old leases retired and caller independently orders guest hazards |
| Task -> Compact | Counts SSBO | Primitives | Same |
| Compact -> Mesh | Newly generated dispatch args, map, payload | Full | Same |
| Mesh -> Prefix | Counts SSBO | Primitives | Same |
| Prefix -> Scatter | Offsets and valid count; dispatch grid unchanged | Primitives | Same |
| Scatter -> Draw | New index stream and modified indirect draw args | Full | Same |

The prefix writes args words 8..15, not the compact dispatch grid at words 0..2. Scatter may atomically zero the index count, so Full must remain before the final indirect draw. Both paths retain Shader|L2 invalidation. There is no new barrier, readback, blocking wait or allocation.

## Arena and diagnostics

Same-queue pressure: stop nonblocking fence queries at the first free page. Prior leases remain tracked and ordered by the existing entry Full. Foreign queues require all older geometry users to retire; poll all in that case. Explicit poll/fini still examine every in-flight page. Errors are quarantined when observed, never treated as successful retirement; an unqueried fence's status is not established. No new waits. With 16 in-flight pages and the first retired, one poll instead of 16 (15 fewer calls, 93.75% in this case); this is not a frame-time benchmark.

The developer candidate is off by default and can only be enabled before arena allocation. The first nonzero batch of a lease with every prior page free may replace entry Full with Primitives. The proof is consumed before recording (including failure); no subsequent nonzero batch in that lease qualifies. A no-work call preserves the proof. Guest hazards must be independently ordered by the caller; this is not a certified production mode. Raw encoder defaults to Full. No automatic activation.

Task path: 3 Full + 3 Primitives normally, 2 Full + 4 Primitives on a qualified candidate entry. Direct path: 2 Full + 2 Primitives normally, 1 Full + 3 Primitives on a qualified entry. No reduction of total barriers or cache invalidations in this change. The new stream counters record emitted Full/Primitives/L2/relaxed entries; not GPU timing.

## Verification

Host C11 `-O2 -Wall -Wextra -Werror` and ASan+UBSan passed against the uploaded real Deko3D header. The targeted executable checks 40,000 synthetic dependency sequences (200,000 edge selections), the protected indirect edges, unknown-edge fallback, one-shot qualification, failure consumption, zero-work behavior, foreign-queue retirement, timeout/fault handling and all 16 first-ready positions. It compiles seven exact extracted production arena functions; verified Git blob hashes: header 0b7c853358db7744e9d16341da05113f8b7300d3, extracted functions 341e3b2e00bb1b5133806b910b3882b320bba834, mock a0468bbccc7c7d67f4ece0867f5b1118715e89d2. The existing full synthetic encoder test has a new qualification case but was not run in this environment. Full devkitPro cross-build, real shader pack and hardware stress/timing remain pending. No claimed FPS gain.

Next: Native Mesh Indirect Execution, then hardware qualification with alternating direct/task draws, arena reuse across lists, invalid argument handling, GPU time and output comparisons.
