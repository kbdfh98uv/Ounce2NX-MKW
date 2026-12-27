# Ounce2NX v0.1.3 — upstream implementation study

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../../final-status.md).

Source: user-supplied Ounce2NX-main.zip, 998 non-directory entries, SHA-256 ebc2f77ab408a5edb59d3aa7d28bc1d470c96c31ea1ff82aaa9359187620d5f2. Version from include/o2n/version.h. The archive has no established commit metadata. Confirmed that the Git blob IDs of src/runtime/romfs_boot.c, src/runtime/nvn.c and tools/shaders/o2n_shextract.py match fork dd0ec24 exactly. This is static source review, not a complete audit of all 998 files or a hardware test.

- [Native CPU, boot and Horizon compatibility](cpu-runtime.md)
- [Memory and RomFS](memory-romfs.md)
- [NVN, Maxwell shader translation and graphics](graphics-shaders.md)
- [All three game profiles and optimization lessons](game-profiles.md)
- [Diagnostics, implementation priorities and validation](mkw-application.md)

## Key findings

1. The original AArch64 game executes directly; the runtime rewrites incompatible instruction sites, intercepts kernel SVCs, hooks SDK exports, and maps its modules in its own process. No full CPU recompilation or JIT.
2. Graphics are reconstructed through a native deko3d backend and offline Ampere-to-GLSL-to-DKSH translation, not an Ampere interpreter on the console.
3. Lazy virtual heap, zero-memory reclaim, texture mip trimming and sparse GPU mappings solve different parts of the RAM problem. None increases physical memory.
4. Actual render targets, shadows, effects, simulation/present cadence and engine-specific data lifetimes require per-build patches.
5. **Confirmed static blocker:** RomFS walker rejects more than 32,768 files/directories; MKW 1.8.0 has roughly 206,202 files alone per mkw-recomp. Fix capacity and peak metadata footprint before full-dump boot.
6. **Confirmed missing implementation:** mesh/task stages are omitted by extraction; NVN mesh draws are logged no-ops. Determine which MKW passes depend on them and implement a bounded fallback; do not assume simply dropping foliage is safe.

The three upstream games are explicitly work in progress. Profile comments identify which experiments ran on console, which were checked with Unicorn and which remain unverified. Preserve this evidence distinction. No code from the game dumps or reference projects has been imported by this research commit.

- [P01/P02: RomFS alternatives, host benchmark and preferred raw image design](romfs-alternatives.md)

- [Packed RomFS implementation and host test evidence](romfs-implementation.md)

- [MKW physical memory strategy, alternatives and accounting probe](memory-strategy.md)

- [Hybrid memory: mandatory lazy mode and kernel telemetry](memory-implementation.md)
