# MKW 1.8.0 — physical memory strategy (2026-12-07)

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../../final-status.md).

Research decision proposal only; no production implementation changes. Reviewed the supplied Ounce2NX, nxnative and mkw-recomp ZIPs. Verified Git blob hashes of commit_boot.c, gate.c, reclaim.c, nvn.c, nvn_dk.c, nvn_vpool.c, config/game.npdm.json and scripts/pack-game.py match fork HEAD cdbc913. No dump or Switch hardware measurements.

## Evidence and interpretation

- nxnative dm/games/0400C3F00006E000/game.tsv and README.md: 1.8.0 SetHeapSize request 0x1de400000 = 7652 MiB = 7.47265625 GiB; reference pool 9216 MiB. Base game's nnMain fixed allocation ~7.04 GB (not verified for 1.8.0). 1.8.0 alias high-water +2.47 GB in first 15 s is an address reach, NOT measured physical bytes. Base-game six 8192x8192x68 terrain arrays materialized whole caused GPU OOM; placement sparse textures and shared physical tiles resolved that host issue. Mac reports 3 GB -> 1 GB placement heaps after aliasing in one comparison and approximately 7 GB wired in another, but host/backend/version conditions differ; cannot use those as Switch usage. Source docs/reference/memory.md describes Switch 1 64 GiB VA alias region (not physical memory). Usual reference application pool 3285 MiB on 4 GiB unit; use actual raw GetInfo 6/7 and non-system accounting on hardware, not assumed constant.
- Ounce2NX common/config.c defaults to lazy, 9728 MiB, 64 KiB even when profile omits memory setting (including Fast Fusion). Pokopia explicitly sets these. commit_boot.c reserves top of alias region, requires at most half of alias range, unoccupied span and nonzero system resource; self-test must pass. gate.c virtualizes GetInfo so 9728 is not necessarily the exact heap requested; logs actual request. SetHeapSize checks 2 MiB alignment and cap. Boot currently falls back to real heap if lazy init fails; a title requiring huge heap must fail clearly rather than assume fallback will fit. Don't fake success or reduce size returned without auditing engine assumptions.
- config/game.npdm.json reserves 32 MiB system resource; pack-game.py copies it, while nxnative reports original 64 MiB. More resource may allow more kernel mapping blocks but costs physical budget; neither insufficiency nor acceptance of 64 MiB on this hardware established. Measure SystemResourceSizeTotal/Used and result codes; reclaim already stops with <8 MiB remaining. Reference: https://switchbrew.org/wiki/SVC and https://github.com/switchbrew/libnx/blob/master/nx/include/switch/kernel/svc.h.
- Existing zero-fill hook skips untouched zero chunks. Reclaim only safe zero pages or explicitly dead ranges, skips pinned/GPU/SVC regions, pauses guest for verification; threshold 512 MiB free, urgent 256 MiB, nominal background pause 4 ms and urgent 8 ms; prior upstream measurements 104–190 ms frames from clustered pauses. A failed map may wait up to 2 s; no amount of zero reclaim removes live nonzero resources. Don't increase reclaim aggressiveness blindly.
- nvn.c tex_cut explicitly excludes NVN_POOL_VIRTUAL, PHYSICAL, COMPRESSIBLE and all non-2D targets, render targets/video/depth etc. 512 cap helps eligible ordinary textures, not necessarily virtual terrain arrays. It also checks CPU initialization, layout compatibility and cut selftests. This is a concrete limitation, not evidence of a current MKW failure. nvn_vpool.c implements sparse GPU mappings and physical aliases; plain-range/full-pool alias fallback cannot implement arbitrary sparse remaps. Verify existing selftest and actual residency; optimize mapping lifetimes and engine tile request budget, not full-materialization.
- mkw-recomp runtime/gfx/vk/tex/README.md: pressure evicts recreatable idle images above 90% down to 80%; prefetch uses up to ~2.7 GB extra VRAM and costs CPU, off by default. runtime/core/memory/memory_spill.c: Linux-specific host page protection and scratch file for runtime-only texture source pools; not general guest paging. Same data may be aliased by CPU/GPU in Ounce2NX, so copying host eviction/spill policy is unsafe. Reference 1.8.0 patches-mkw-180.txt output/display/shadow include actual size and pool allocation changes; verify old words locally, don't transplant PC hook branches.

## Confirmed accounting limitation (portable reproduction)

common/commit.c o2n_commit_bytes returns chunks << shift; partial reclaim sets holes without decrementing chunks. o2n_commit_mapped_bytes also counts chunks. This is a coarse upper bound for partially unmapped chunks, not exact resident RAM. gate.c lazy_info uses it for virtual used-memory calculations; effect on MKW unknown. Do not subtract cumulative reclaimed bytes (some were remapped). Use raw kernel total/used as global authority; precise per-page accounting if needed must include fault assembly, partial reclaims, remaps and concurrent transitions.

Host cc -O2 -Wall -Iinclude probe.c src/common/commit.c, fake callbacks only, no kernel or hardware. Output:
- before physical=65536 chunk_counter=65536
- partial reclaim physical=32768 chunk_counter=65536 holes=1
- remap physical=65536 chunk_counter=65536

Reproducer:
```c
#include "o2n/commit.h"
#include <stdio.h>
#include <assert.h>
static uint64_t phys;
static uint32_t map(uint64_t a,uint64_t n){(void)a;phys=n;return 0;}
static uint32_t unmap(uint64_t a,uint64_t n){(void)a;phys-=n;return 0;}
static bool plain(uint64_t a,uint64_t n){return a&&n;}
static uint32_t protect(uint64_t a,uint64_t n,bool w){(void)a;(void)n;(void)w;return 0;}
static int zero(const void *p,size_t n){(void)p;(void)n;return 1;}
int main(void){
 O2nCommit c={0};uint64_t bits=0,holes=0;
 assert(o2n_commit_init(&c,0x100000,65536,16,&bits,map));
 c.limit=65536;o2n_commit_set_holes(&c,&holes);
 assert(!o2n_commit_range(&c,c.base,1));
 O2nReclaimOps ops={plain,protect,unmap,zero};
 printf("before physical=%llu chunk_counter=%llu\n",(unsigned long long)phys,(unsigned long long)o2n_commit_bytes(&c));
 assert(o2n_commit_reclaim(&c,c.base,32768,&ops)==O2N_RECLAIM_DONE);
 printf("partial reclaim physical=%llu chunk_counter=%llu holes=%d\n",(unsigned long long)phys,(unsigned long long)o2n_commit_bytes(&c),o2n_commit_has_holes(&c,c.base));
 assert(!o2n_commit_range(&c,c.base,1));
 printf("remap physical=%llu chunk_counter=%llu\n",(unsigned long long)phys,(unsigned long long)o2n_commit_bytes(&c));
}
```

## Alternatives

1. Reserve larger virtual heap only: existing solution for address compatibility; no physical savings beyond lazy behavior.
2. Clamp SetHeapSize / engine heap sizes: only after verified allocator behavior; global clamp can break fixed allocations, must avoid.
3. Fine-grained chunks: 64 KiB initial, 16 KiB experiment if sparse CPU touches dominate. With 9728 MiB reservation, one bit per chunk bitmap 19 KiB at 64 KiB vs 76 KiB at 16 KiB vs 304 KiB at 4 KiB. Mapping calls for a contiguous 256 MiB through chunk-by-chunk path 4096/16384/65536 respectively; hypothetical, not measured. Smaller chunks reduce overcommit for sparse accesses but add syscall/metadata/fault overhead. Keep baseline until evidence.
4. Reclaim zeros/dead known resources: already supported; validate and tune only on measured pressure, avoid stutters and pinned pages.
5. GPU sparse and physical page sharing: high priority; verify supported map/unmap and alias semantics, avoid duplicate backing. Essential for terrain.
6. Lower asset residency at source: preferred complement. Ordinary mip cut, actual render target/shadow allocations, reduced terrain tile residency and LOD, bounded scratch/staging, avoid duplicate caches. Reduce working set without needing SD page faults. For virtual textures change the engine's tile request budget or mapping policy with correctness evidence; don't simply apply generic 512 cap to virtual pools or drop mapped pages arbitrarily.
7. Discard/reload immutable assets: if needed, only when ownership, reconstruction recipe, stable offsets and completed fences are known. Bounded cache and prefetch, no double backing or arbitrary CPU access eviction. Engine-owned streaming preferable to reconstructing all allocations generically.
8. Offline reduced assets: possible with format-aware tooling and checks (headers, hashes, sizes, offsets, shader dependencies); keep original dump, not blanket image resizing. Prefer existing engine knobs.
9. Compression in RAM: possible cold-data cache only; CPU overhead and decompression scratch, compression ratio unknown, GPU-visible bytes must be usable. Not initial solution.
10. SD spill / swap: reject for first playable build. Horizon lacks drop-in Linux swap; would require custom fault-safe backing, separate service thread, pinned pages and synchronization, random I/O latency/wear. Packed RomFS is read-only asset source, not swap. Consider only measured cold immutable data as last resort.
11. Expanded-memory OS modes or physical RAM mods: change target, don't rely on them; overclock changes throughput not capacity.
12. Rewrite allocator or full emulator: unnecessary and invasive; native A57 + existing runtime preferred.

## Recommended implementation after approval

Hybrid: keep existing lazy heap at 9728 MiB/64 KiB and require selftest success for MKW; use actual kernel accounting plus existing detailed logs, distinguish VA/committed/pinned/aliased bytes. Start low rendering (candidate 704x396, dynamic floor 576x324 if profile actually supports it), 512 regular textures, video capture off, optional shadows off only through verified game-specific settings. Use sparse tile residency with physical-page sharing, actual engine texture/render allocations, bounded scratch; preserve fences and active data. Do not add a generic pager or new global allocator.

For the first real run, collect total and used real physical memory at runtime start, after ExeFS map, after heap initialization, title screen, grid, during race and results; min free/high-water, system resource use, virtual request, map errors, faults/s, reclaim MiB and pauses, GPU physical backing vs aliases, texture/terrain mapped unique pages, scratch and peak load. Global raw used includes runtime and GPU backing where charged; avoid counting GPU aliases twice. Existing log_memory, reclaim_log_status and nvn_mem_status already offer much of this; use focused logs, not heavy full trace for performance. Target 512 MiB free when practical, urgent 256 MiB as existing thresholds, not a claim of guaranteed headroom. On reference 3285 MiB, 512 free implies <=2773 MiB total charged. If sparse terrain dominates reduce tile working set; if ordinary assets dominate reduce texture/LOD; if kernel mapping metadata exhausted adjust chunk size/resource only then; if irreducible CPU live data exceeds physical budget investigate engine pools before any spill. Validate one full race twice, loading peaks, game speed and no OOM. Current status: research only, no real memory measurements or Switch-specific build, P03/P04 remain open. Packed RomFS build/mount remains pending hardware.
