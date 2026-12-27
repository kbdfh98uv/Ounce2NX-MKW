# Conditional rendering: MAXWELL_B predicate candidate

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../final-status.md).

SDK 1.8.0 identity pinned by profile 917504. Reviewed the actual private SDK decompiler output at RVA 0x6a2840 and MAIN callers, including 0xb2950, 0xb2c20, 0xbe740, 0x49d7c0, 0x2608680 and 0x2653320. The SDK accepts mode 0/1, with other values leaving the recording unchanged. Observed MAIN calls use mode 1 and 32-byte stride (two 16-byte reports); they include graphics and clear paths. No proprietary command words are copied.

NVIDIA's public MAXWELL_B class describes SET_RENDER_ENABLE_A/B/C (0x1550/54/58) and equal/not-equal modes 3/4. Nouveau uses the comparison modes for paired query reports. Deko3D's public dkCmdBufReplayCmds copies a raw packet and its 3D subchannel is 0. The runtime now records the predicate and emits a scoped four-word packet plus one-word reset around each conventional guest graphics draw/clear, including the final graphics phase of authorized mesh lowering. The existing GPU ordering and memory barriers remain in place; no added CPU wait or readback. Clear deduplication is disabled while a predicate is active because a predicated clear may never execute. A conditional state is per queue and SetRenderEnable clears it.

Known limitations: the physical pool or partial block must cover both reports; virtual-only or unknown mappings are logged and skipped rather than issuing an unsafe GPU access. Conditional volume clears that need an internal copy are explicitly unsupported. Compute/copy conditional variants remain unsupported. Mesh condition scope and Maxwell counter visibility, actual clear behavior, and packet acceptance require physical validation. The current host tests verify packet encodings and actual recorder behavior, not the GPU. Draw counters measure issued commands, not whether the hardware predicate accepted them.

Public references (interface facts only):
- https://github.com/NVIDIA/open-gpu-doc/blob/master/classes/3d/clb197.h
- https://github.com/devkitPro/deko3d/blob/master/include/deko3d.h
- https://github.com/devkitPro/deko3d/blob/master/source/maxwell/helpers.h
- https://fossies.org/linux/mesa/src/gallium/drivers/nouveau/nvc0/nvc0_query.c
