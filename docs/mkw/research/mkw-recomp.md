# mkw-recomp — reference study

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../final-status.md).

MIT (Adrià), with additional component licenses. PC AArch64-to-C ahead-of-time recompiler and Vulkan NVN2 runtime. Most valuable for exact game version, known game functions, independent shader decoder and renderer semantics. Do not replace Ounce2NX's native CPU path.

## Version and patch catalog

`recomp/versions.py` distinguishes 1.0.0, 1.8.0 and 1.9.0 by NSO build ID. `recomp/patches-mkw-180.txt` contains 97 spin records (81 main, 2 subsdk0, 10 subsdk1, 4 sdk), 13 sets, 68 site records, counted from the supplied archive. Each site records expected and replacement words. Sets: lan, zstd, output, camera, aspect, uiproj, vertplus, fpcam, display, shadow, seed, logichz, motionbatch.

High-value candidates: output/display (actual RT dimensions vs window crop), shadow (renderbuffer and allocator pool sizing together), logichz (simulation and interval), motionbatch (whole-pose budget for shared memory), camera/aspect (only if required). `main+0xb72c0` is the reported shadow RenderBuffer function, `main+0xeb1870` allocator setup. Logic writers are documented near `main+0x8d3f0` and `main+0x8de90`. Do not copy host branch words: they target mkw-recomp's own patch page. Implement corresponding native hooks/caves only after local word/fingerprint checks. Spin records are discovery hints, not permission to remove locks.

`recomp/lifter.py` describes RETAA/RETAB, LDAPR, PAC/AUT/XPAC treatment; compare against existing Cortex-A57 rewriter; preserve ordering and semantics. `tools/cpu/spin_waits.py` is a candidate analysis tool, not a runtime dependency.

## NVN2 and graphics

- `runtime/gfx/nvn/procs/nvn2.c`, `nvn2_procs.inc`, `nvn2_devinfo_180.inc`: function signatures, extension procedures, device query values for API 231.39 (1.8.0). Compare to Ounce2NX NVN ABI. Do not claim unsupported hardware capabilities just to pass startup.
- `runtime/gfx/vk/tex/vk_sparse.c`: 64 KiB virtual pages, layer-major tile layout, alias physical pages, separately backed mip tails, release after unbind fence. ASTC conversions for Vulkan are platform-specific; Switch Maxwell supports different formats natively. Key invariants apply to `nvn_vpool.c`; avoid full image allocation.
- `runtime/gfx/vk/exec/vk_mesh_cs.c`, `runtime/shaders/mesh/mesh_compact.comp`: compute expansion of task/mesh, scratch held until fence, reusable chunks. Reference measured ~75 MB scratch traffic per race frame; its 96 x 16 MiB spare cap is not acceptable on a 4 GB shared-memory console. Bound scratch and verify draw correctness before adopting. A reduced foliage path is an option only after establishing safety.
- `runtime/gfx/vk/tex/README.md` describes texture pressure, eviction of recreatable images, mip dropping, CPU/GPU ownership, aliasing and writeback. Avoid PC prefetch behavior which spent up to ~2.7 GB extra VRAM and added CPU load in races. Reuse behavior, not Vulkan resource code.
- `runtime/gfx/vk/exec/README.md` describes draw-cache, descriptor reuse and hazards. Preserve barriers for dependent reads/writes; experiments report some reuse strategies slower, so not all are beneficial.
- `runtime/core/memory/README.md`: early read waits for pending GPU writer; page marks and Linux spill mechanisms depend on lifted code or OS. Ounce2NX executes actual code on Horizon, so these are not drop-in. Never introduce synchronous SD paging as a first solution.

## Shader toolchain

`tools/shaders/extract.py` reads BNSH and agl packages (including NUP), has stage control (0xd8) and graphics SPH (0x80), keeps stage and program pairs, scans embedded NSOs. `tools/shaders/translate.py` emits GLSL/SPIR-V and reflection; `sm86/decode/sass_decode.py`, `sm86/translate/glsl/*`, `sm86/translate/frontend/flow.py`, `flow_sim.py` provide independent translation/flow reference. Check license of decoder (`LICENSE.nvsass-disassembler`) and other source components. Reuse host diagnostic ideas: operand_check.py, decode_check.py, mma_check.py, flow_check.py and glsl_cpu.py. Different shader hashes/pack format from Ounce2NX; don't copy generated packs. GLSL or SPIR-V output is not Maxwell machine code.

`docs/project/performance.md` states game targets 60 FPS in races, native automatic fallback 30; over 33.3 ms can slow simulation even at 30. Track game speed alongside FPS. PC hardware benchmarks are not Switch 1 predictions.
