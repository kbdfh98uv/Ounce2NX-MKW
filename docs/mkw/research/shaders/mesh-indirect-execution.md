# Native Mesh Indirect Execution

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../../final-status.md).

Implementation: [c56e6de](https://github.com/kbdfh98uv/Ounce2NX-MKW/commit/c56e6def5296361f774b174b102c1d6add0cda61).
Target: Switch V1 / Tegra X1 / Maxwell. Reference-only one-dimensional `{count, first}` uint32 ABI (nxnative dm/gfx/nvn/dmsh_abi.h). Not confirmed for the original NVN2 SDK. The private investigation is indexed in [key research](../local-research-2026-12-08.md).

## Runtime design

A single one-lane compute pass reads exactly eight GPU bytes from a caller-certified mapped extent. It compares count to the largest safe arena batch and checks first+count-1 without unsigned overflow. Invalid or empty input generates a single dummy group with logical count zero; existing wrappers return before guest work, compact/prefix/scatter produce a zero-index draw. No truncation or split of oversized commands. Status at private args+76 records 1 (capacity) or 2 (overflow); it is overwritten on reuse and not an asynchronous guest-visible fault mechanism.

Two aligned GPU parameter regions (512 bytes total reserved after the planned layout) contain dynamic task and finalization data. The existing args page has 192 bytes of padding after the original 64 bytes; sanitized dispatch arguments use its +64 region, disjoint from compact and indexed draw args. The previous host upload of 512 bytes is retained as immutable limits. The actual count/first are not mapped or read by the CPU. The reference path adds one compute dispatch and one Full barrier with Shader/L2 invalidation. It does not use the experimental relaxed entry policy. The original source is never used directly as command-processor dispatch parameters.

Task path: Prepare -> Task indirect -> Compact -> Mesh indirect -> Prefix -> Scatter indirect -> DrawIndexedIndirect. Direct-mesh path: Prepare -> Mesh indirect -> Prefix -> Scatter indirect -> DrawIndexedIndirect. Existing direct records and v1 packs are unchanged.

Optional `O2NMSPK2` pack: manifest `indirect_abi: count-first-u32-reference` opts in. Header's formerly reserved word holds the role-7 helper ID; digest, stage and local-size checks remain mandatory. v1 rejects a nonzero reserved word or role 7; direct execution works with both formats. No implicit enablement; a v1 pack rejects indirect recording. The service and arena expose explicit indirect methods; no additional heap allocation or blocking wait per draw. Return true means recording accepted, not GPU count success.

## Validation

Actual sanitizer GLSL compiled and ran 512 synthetic cases on Mesa llvmpipe OpenGL 4.5; both task and direct modes, random and boundary counts, zero, overflow and full uint32 input. C oracle compiled with -O2 -Wall -Wextra -Werror and passed 330,240 boundary combinations plus address cases, also under ASan/UBSan. Verified blob hashes of local header cc11ab9edb20f3a847b13be6adde88bd3a87c5a9, GLSL 10904079899c4e8a24172e0d205269d4e2fb2457, C test e2b98e0afafc821d8a8d8420f3d8016eb2eaf188. The repository test uses the existing EGL helper with the same cases; standalone EGL validation used an independent minimal driver harness. Added v2 pack/encoder mock regression cases, not executed here. No full checkout (DNS failure), devkitPro cross-build, UAM compile, or GPU hardware certification. Public-tree rules reviewed; full make check-public requires checkout and was not run. The real NVN draw hook remains disabled.

## Gates

- Confirm SDK argument layout, signedness, mapping and lifetime; validate real producer and consumer hazards; ensure no guest resources alias the private arena.
- Confirm GPU-generated UBO visibility and indirect arguments on Maxwell; compile actual v2 helper with UAM.
- Exercise full synthetic task/direct encoder, v1 rejection and v2 malformed packs, zero/oversized arguments, mixed conventional rendering and fence retirement. Real MKW counts may exceed one batch; do not silently drop these in a supported runtime. 3D/multidraw and large indirect splitting remain unsupported.
- Hardware certification and trace-based performance/geometry comparison before advertising or enabling the real NVN path.
