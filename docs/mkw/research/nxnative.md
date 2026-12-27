# nxnative — reference study

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../final-status.md).

MIT (seedds); retain relevant notices. Native ARM64 Apple silicon host with Metal; not a Switch V1 implementation. Primary game source: `dm/games/0400C3F00006E000/README.md`, `game.tsv`, `patches.py`, `validated.tsv`. Its documented base game and 1.8.0 race results are external evidence only.

## Boot, memory and services

- 1.8.0 asks SetHeapSize for 0x1de400000 (7.47 GiB); profile models 9 GiB application pool, 8 GiB heap region, 4 GiB alias, 64 MiB system resource. Large virtual reservation must not be confused with committed physical memory. 1.8.0 touched alias +2.47 GB in first 15 s; no later measurement reported for that check. A 7.5 GB host heap region failed initial allocation in the base-game report. Do not reproduce 9 GiB of physical allocation on Switch 1.
- Base-game report: six 8192x8192x68 terrain arrays caused OOM when fully materialized. Sparse texture backing rather than whole arrays resolved the host failure. Review `docs/reference/nvn-objects.md` sections on sparse placement, physical aliases, mip chains, mapping locks and CPU read/write coherence. Transfer the invariants, not Metal calls.
- SDK 21 boot additionally uses Joy-Con mouse pointer, GameChat room event/camera storage, camera context, graphics-system check and HDR metadata. Consult `docs/reference/services.md` (Joy-Con 2 mouse, GameChat at boot, SDK 21 camera). Map behavior to existing Ounce2NX IPC/iface/s2only; check actual request and result types before implementing.
- Movie entry may need syncpoint event semantics; base-game report records a null table call to TryWaitSyncPointEvent, and post-race decoder buffers signaled prematurely. See `dm/host/hle_codec_video.c`, `docs/reference/movies.md`. Ounce2NX has its own movie and vdec workers; adapt event lifetime and generation rather than port VideoToolbox.

## Shaders and rendering

- Corrected 1.8.0 shader split: 11,601 records. Do not reuse base game's 11,558 manifest. BAHS false descriptors outside record slots can pair compute control with vertex code; inspect `dm/gfx/tools/shader_split.py`, `docs/reference/shaders.md` BAHS sections and corresponding fuzz corpus before changing `tools/shaders/o2n_shextract.py`.
- Base-game catalog: 726 compute, 18 mesh, 7 task, 7261 pixel and 3546 vertex. These are not 1.8.0 stage counts. Mesh/task used for foliage; direct and indirect mesh calls remain an open item in its game notes. Do not claim that dropping them is universally safe.
- 168 base-game compute variants declare 48 KiB shared memory. Skipping the dispatch caused black geometry below the sky. Investigate device-specific capacity and dispatch sizing; no blanket zero substitute. Other known issues: uniform references above first KiB; UP2UR, SURED, integer fragment output, depth register after partial writes. Review `dm/gfx/tools/dmsh_ampere.py`, `dm/third_party/ryujinx/src/Ryujinx.Graphics.Shader/Decoders/DecoderAmpere.cs`, `Instructions/InstEmitAmpere*.cs` and `dm/gfx/tests/test_dmsh_ampere_*.py` (paths relative to shader library for Instructions).
- Render conditions affect clears. Preserve conditional execution and synchronization; pipeline look-ahead must not close an active render pass while resolving future attachments.
- Mac 1.8.0 report: all 11,601 shader manifests and 9,591 pipeline interfaces matched in a specific regression, route passed 6,000 frames. Other cold-start builds measured stalls and differing shader counts; use the actual local census, not a fixed unconditional target. The tested Mac was not memory constrained like Switch V1.

## Timing

`patches.py` uses function fingerprints, old words and bounded step (1 or 2 vsyncs) rather than assuming identical offsets across versions. 1.8.0 interval function is main+0x69cbb0, site +0xa4, store +0x140. The mode at framework +0x210 selects interval 2 for the game's own 30 FPS mode; interval stored at +0x214. CPU-only automatic step can cause slow motion when GPU stalls. Preserve native 30 FPS behavior, verify expected words and live timing locally; host state-page stub is not drop-in. See `docs/reference/frame-rate.md` and `dm/tools/patch_nso.py`.

## Preferred imports

MIT parser changes and synthetic decoder tests where the source-file notices permit. Compare with existing Ounce2NX code first; Ounce2NX already has an nxnative-derived decoder and extractor. No complete Metal renderer, Apple service emulation or fixed host address mappings.
