# Native Mesh Hardware Certification

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../../final-status.md).

**Status: synthetic pipeline passed on physical Switch V1; real MKW ABI and replay not certified.** See [experimental runtime activation](mesh-runtime-activation.md).

## Standalone diagnostic

`tests/hardware/mesh` builds an independent NRO with a completely synthetic v2 shader pack, using the project's actual pack writer and patched UAM. The executable links the same mesh encoder, binding cache, arena, session and pack reader as the runtime. No game dump is needed. It draws identical green triangles into a 32x32 offscreen target and verifies generated index and dispatch arguments, first/last group markers, pixels, driver errors and completion fences. The indirect source is GPU-written by a buffer copy. The diagnostic snapshots are not part of the production path.

16 cases cover direct mesh and task+mesh, direct and indirect submission, zero, 257-task capacity overflow, uint32 first+count overflow, maximum first with count one, and 256-task maximum. Four batches per list, 32 lists per policy (128 cases each, 256 total planned). Conservative policy runs first, then the existing opt-in retired-entry candidate; all nonempty images must equal the same reference. Raw GPU timestamp deltas exclude diagnostic copies, include pipeline synchronization and are not game FPS. The first four lists per policy are excluded from the timing average. Arena budget: 8 MiB geometry, two 4 KiB parameter pages, 4 KiB persistent and 1 MiB code (9 MiB + 12 KiB); diagnostic buffers and driver scratch are separate. Five-second fence timeout; do not destroy resources with uncertain GPU retirement. No new work in the normal replay.

## Build and run

On Linux with devkitA64, libnx, deko3d and patched UAM:

```sh
./scripts/build-shader-tools.sh --uam-only
bash tests/hardware/mesh/build.sh
```

Copy `build/mesh-cert/switch/mesh-cert` to the SD card's `/switch/mesh-cert`. Open mesh-cert from Homebrew Menu on a stock-clock Switch V1 (prefer title override). Do not run from the installed game. Press Plus after the result. Retrieve `mesh-cert.log`, `COMMIT`, and `SHA256SUMS`. Record console model, firmware, docked/handheld, GPU/CPU clocks, and repeat the run. A PASS for both policies only qualifies these synthetic cases; it does not certify actual NVN2 ABI or game rendering. A failure must retain the log and stop; never enable the candidate to mask an error.

## Evidence

Local host: portable result verifier compiled with C11, -O2, -Wall -Wextra -Werror; 1,032 positive synthetic snapshots and 24 deliberate corruptions rejected. ASan and UBSan passed. NRO source passed syntax-only compilation using the uploaded actual deko3d declarations with local libnx/runtime declaration stubs (not a cross-build). Python pack generator syntax checked. No devkitA64/UAM installed locally; GitHub clone DNS failed. Follow-up CI [48181454933](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/48181454933) passed 66 host tests, real UAM and cross-build. Owner's physical handheld title-override run without overclock passed 256/256 synthetic cases. See the activation note for sanitized statistics. Real game shader compilation and mixed replay are still pending. No game FPS claim.

## Remaining gates

1. Completed for the synthetic harness: actual devkitA64 and patched UAM, full 66-test mesh suite and public-tree check.
2. Both synthetic policies passed on physical Switch V1. Exercise cross-queue retirement, long stress, and restoration with conventional compute/graphics in a separate test.
3. Use the private research index to verify original NVN2 count/first layout, mapped resource lifetimes, task/mesh/pixel tuple and shader translation; compile the real private pack locally. No proprietary input in public CI.
4. Enable an explicit real-replay opt-in only after the above and compare real geometry and memory, stock clocks and frame times. Real gameplay certification requires a race on the target console.

See [key private research](../local-research-2026-12-08.md) and [indirect execution](mesh-indirect-execution.md).