# PR #1 and the tenth Switch V1 candidate

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../final-status.md).

[RalphElMurr's closed contribution](https://github.com/kbdfh98uv/Ounce2NX-MKW/pull/1)
contains a [guide, a nested 68-file patch and eleven host utilities](https://github.com/kbdfh98uv/Ounce2NX-MKW/tree/8a82d95998031711265a4b7b4159f61e1896e866/docs/mkw/contrib-1.0.0).
The patch targets traumzip/Ounce2NX v0.1.3 at `77a4656`. Its SHA-256 is
`f715a7012aab67acf6c84216f95997c5e922fe53845d0895b7662135f1673be7`.
The contribution's root MIT notice is identical to [LICENSE](../../../LICENSE).
The author credits P4rfa1t/Ounce2NX for the two compiler fixes. The uam patch
applies to the pinned devkitPro source and retains its existing notices.

The author reports about 120 physical tests of **1.0.0** and 12–20 FPS
in the menus, including character, kart and cup selection. They also report
a black 3D background at the title and exhaustion of application memory
during race loading. These are their observations. **1.8.0 has no confirmed
guest frame yet.** Boot nine ended in a CPU fault before the worker peak.

## Port decisions

The patch and tools were reviewed against this fork's device, package,
recording and thread contracts. The integration keeps the current 917504
profile and title identity. All addresses refer to the named build only.

| Contribution area | What is in the 1.8.0 candidate |
| --- | --- |
| Profile, settings, loader, worker and synchronization patches | The [worker analysis](native-core-budget.md) traces the null to an independently selected five-bit mask. Six logical lanes remain visible. Three constructors reduce eligible pools to three or two real workers. Dispatch and pinned jobs follow the real selection. Only the idle mailbox wait retries. Stop flags, work counts and completion events remain authoritative. |
| Original code addresses | The private comparison checks all nine patch words and both scene-size words in pristine MAIN and SDK. **0 of 11 match at those RVAs**. The two-word 2560×1440 materialization also has no exact match elsewhere in MAIN. A 1280×720 swapchain in run nine coexisted with three 3840×2160 images using 95 MiB. Internal resolution remains open. |
| CPU, RO loading, host library, CPU scanner and rewrite tests | Keep the existing CASP and PACGA implementations and their AArch64 tests. No second rewrite ABI or per-title instruction exceptions. |
| Decoder, VPX and movie tools | Retain the reviewed SDK 21 decoder entry points and native handles. Set the deferred VPX worker to a single decoder lane for the verified worker profile, including before the peak. Keep the existing adaptive budget elsewhere. |
| NVN control memory, submit, recorder and replay | Freeze each asynchronous batch's descriptor chains before returning to the producer. Preserve the original command payload lifetime. Up to 512 entries per slot use 256 KiB total. A batch that does not fit runs synchronously in order. Walkers detect cycles and check every memory region. Remap eligible zero pages and recheck, refusing lost or deliberately discarded data. Record the first failed operation, size and reason flags. |
| GPU indirect draws and events | Read count and arguments in queue order through the uncached staging buffer, in batches of at most 64 KiB. Check the actual indexed interval and replay the checked copy with the original predicate. Zero work stays empty. Preserve base vertex sign. No arbitrary ceiling on valid counts. Align CPU and GPU event handling, flush CPU writes and use actual GPU waits, signals and visibility barriers. |
| GPU program visibility, diagnostics and presentation | Invalidate shader and L2 caches on the first bind on each queue after an upload. Handle the auxiliary compute queue separately. Count graphics commands targeting the live window texture generation. Poll a pending readback even with the overlay off. Keep the existing RomFS recent-read ring, timing, map pressure and kernel samples. |
| Formats, sparse mapping, virtual pools, reclaim and SVC cache maintenance | Keep the existing X1 scratch factors, sparse layout, shared handles for exact physical intervals and 24 MiB transfer heap. Keep all live pool spans protected during reclaim and distinguish unstarted threads. Flush resident portions of the lazy heap, including discontiguous regions inside a chunk. Propagate kernel failures. |
| VI, IPC, graphics service, self-tests and stalls | Keep the OS VSync event and actual error handling. The SDK abort suppression, always-signalled VSync fallback, fabricated event completion, forced pool stops and failed-channel replay shortcuts could conceal a fault or retire unfinished work. They are excluded. |
| Performance options and memory aliases | The PR's 256 MiB physical folding can alias different live pages. This profile's 256 KiB sharing window covers resident small allocations. It cannot fold unrelated terrain. Effect skips and heuristic scene replacement stay off. |
| Conventional shaders, extraction and engine cache | Import the graph traversal and integer multiplication fixes in `tools/shaders/uam/o2n-uam.patch`. Force a fresh DKSH build after the compiler change. Accept python-zstandard on hosts without the standard or backported reader. Verified extraction reports absent zstd support. Report stage gaps, compiler identity and the historical inventory warning. |
| Mesh/task stage, translator, pack and test changes | Retain the fork's separate task/mesh bindings, capture, exact program tuples, restore hooks and activation checks. The author counted 7 task and 18 mesh keys. The [1.8.0 inventory](local-inventory-180.md) counted 7 and 19. Aliasing tessellation slots, positional pairing or a second incompatible pack layout cannot certify these programs. No game mesh activation is inferred. |
| Raw RomFS, transfer, texture and host pack tools | Port the useful transforms to [private host tools](../../../games/mario-kart-world/tools) and rebuild the existing multipart raw image. The file table contains the exact new compressed lengths. This avoids new overlay state, absolute offsets, skippable padding, serialized Python objects and extra guest RAM. Keep the original image for rollback. |

The guide describes three cores in the pool maker. Its actual `cores.ini`
ends with `0x5280008a`, a move of **four** into w10. The author's comment
mentions 4 + 3 workers and 95/96 threads. The tenth candidate keeps the
tested 1.8.0 selection logic and saves three creation requests per matching
instance. The peak simultaneous instance count and hardware progress are
unknown. The old 1.0.0 pool-sync cave could force a worker stop on timeout,
which would not establish completion of that worker's jobs.

## Reproduction and evidence

The private tests accept the owner's ExeFS. The optional contribution argument
points at the nested patch file from the exact commit above. It is checked
by SHA-256 and read as data. No patch is applied to the dump.

~~~bash
make shader-tools
python3 -I tests/profile/verify_mkw_menu.py /path/to/exefs --contribution /path/to/ounce2nx-mkw-1.0.0.patch
python3 -I tests/profile/verify_mkw_workers.py /path/to/exefs
~~~

The menu check compiles a temporary MAIN-only subset. In this run all 15
segment hashes and 15 original hook words matched. MAIN yielded 96 stage
records, 45 linked program pairs and 40 unique keys (11 VS and 29 PS).
Translation and compilation passed for all 40. The pack reader confirmed
every key and DKSH stage. Comparing against compiler `6f5c8745a605bd60`,
all 40 modules were byte-identical. The synthetic signed-product shader
**did** change. UAM `cb4b40da7dfd5490` emitted single-negation shifted
adds for −7 and −15 and preserved −9 and −17 as signed multipliers.
A separate differential check of 420 generated fragments with branches
and early returns found 409 identical binaries and 11 where the old compiler
emitted no EXIT and the new one emitted one. Both compilers accepted all
420 inputs. The [isolated regression](../../../tests/shaders/test_uam_menu.py)
retains a two-branch example that reproduced the missing EXIT without any
integer multiplication. These are instruction checks. The translator
self-tests passed. Rendered pixel values still require GPU verification.

Run nine loaded 3,893 private shaders. The earlier full extraction recorded
11,539 conventional keys before the additional NDSR work. Counts alone
cannot establish which shaders are absent or needed for the first image.
Follow the [full build and preflight](../../../games/mario-kart-world/README.md#install-a-conventional-shader-pack)
with a new output folder. Check the private failure list. **Never install
the MAIN-only test subset in place of the full pack.**

The [private worker replay](native-core-budget.md#reproduction-and-limits)
reproduced the original abort with only two initialized rows. The corrected
case filled all five, with six scheduled dependency graphs, inline work
and 1,536 affinity and activation cases. Host fixtures also exercise
overwritten control storage, map holes, lost data, malformed indirect ranges,
fences, event arithmetic, queue visibility and texture transformations.

The present probe associates a fenced source grid with the window slot,
the cumulative number of color draws issued there, the number of valid
samples and the number differing from the first sample's low 24 bits.
Compute, clears and runtime overlays are excluded from the draw count.
A predicate may still suppress a draw. A clear can be nonblack. A video
copy can fill the screen without a draw. Confirm an actual guest picture
against the displayed image and log before claiming the first frame.
A physical boot, full RomFS build, full shader pack, RAM savings and menu
progress are all unverified for this candidate.
