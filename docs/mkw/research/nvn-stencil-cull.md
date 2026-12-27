# NVN2 stencil cull state, and related rasterization audit

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../final-status.md).

MKW 1.8.0, SDK/MAIN identities pinned in profile 917504. Reviewed private SQLite, selected SDK and MAIN pseudocode, and the non-resolver reference matrix. No original instruction words, tables or code are distributed.

The SDK setter at RVA 0x68fbc0 takes a comparison enum, reference and mask, recording an eight-bit comparison (enum minus one) plus two eight-bit operands. MAIN +0x18405d0 calls it with equal comparison and both operands 255. This is independent of the normal stencil test. MAXWELL_B SET_ZCULL_CRITERION provides those same fields. Deko3D initializes the same register using a cached macro, and its ordinary stencil state setters do not write it. The backport now records the typed state and emits the public register method on the graphics service thread. A per-queue cache avoids redundant criterion changes; no allocations, waits or CPU readback. The hardware hint is a candidate until console validation. Host tests exercise the actual recorder and replay case, all 524288 valid combinations, invalid enums and queue isolation.

Related findings: the SDK color reduction enable at 0x68faa0 and thresholds at 0x68fb10 have 4 and 12 additional indexed MAIN references, respectively. MAIN enables the feature and requests format classes 0,1,3,4,5, then resets thresholds and disables it. The SDK's class-to-method lookup table is not present as bytes in this handoff. MAXWELL_B has six threshold registers, including the six-bit FP11 field, but matching all classes without the table is not established. Retain the existing disabled reduction behavior until verified; this may cost bandwidth, but avoids enabling unqualified approximate color reduction. Geometry processing mode at 0x68a030 receives 0,1,2 in MAIN and invokes a different generation's method; do not equate it with the normal geometry shader stage or skip mesh draws. Compute overlap at 0x690160 records a scheduling directive, not a direct GPU register. No guessed scheduling or mode equivalence is enabled. The VRS APIs still need typed fallback and hardware feature review.

Public interface references:
- https://github.com/NVIDIA/open-gpu-doc/blob/master/classes/3d/clb197.h (SET_ZCULL_CRITERION and REDUCE_COLOR_THRESHOLDS)
- https://github.com/devkitPro/deko3d/blob/master/source/maxwell/engine_3d.def
- https://github.com/devkitPro/deko3d/blob/master/source/maxwell/gpu_3d_base.cpp
- https://github.com/devkitPro/deko3d/blob/master/source/maxwell/gpu_3d_state.cpp

Host tests are encoding/recording tests, not GPU readback or FPS evidence.
