# NVN indirect draws with a GPU count

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../final-status.md).

The reference MKW runtime identifies an indexed indirect-count caller in its run 43. The draw records occupy 16 bytes for array draws and 20 for indexed draws, as consumed by Deko3D's native Maxwell indirect commands. The previous recorder translated only the first 16 bytes of either array. It could leave later draw records beyond the partial mapping. The previous replay also required a CPU alias of the count and could skip a draw list whose count was written to GPU-only memory.

Recording now translates the full strided argument span. Replay copies the count into the existing queue's CPU-uncached staging block, after earlier GPU writes, and waits for completion before the CPU reads it. Replay checks the actual capped count's argument span against the live mappings, including pitch runs in a virtual pool, before recording the GPU draws. Individual index values still come from the guest's GPU buffers. Cross-queue dependencies still follow the game's fences. The queue wait remains a performance cost.

Host coverage uses the production recorder and replay function with a mocked queue. Cases cover packed and padded arguments, a GPU count greater than the maximum, a count smaller than the maximum, an insufficient argument mapping, and a failed readback. The physical gate is a trace of a real indexed count followed by the resulting draw or frame on Switch V1.

References: [MKW caller and ABI](https://github.com/adriadam10/mkw-recomp/blob/5675ef1598637ced4f81ca9067e44956a81991ea/runtime/gfx/nvn/api/nvn_api_state.c), [Deko3D indirect commands](https://github.com/devkitPro/deko3d/blob/373bfd43d8b2d805fa2eb7d406dbb823032df958/source/maxwell/gpu_3d_base.cpp).
