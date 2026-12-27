# Third physical boot on Switch V1: native camera image ABI

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](final-status.md).

The owner ran build `7acccdaae9eb3f2c` from the [CI artifact](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/48631135778/artifacts/16448476165). NVN2 231.39 was confirmed again. The runtime loaded the private 3,893-shader pack, reported scratch multiplier 256, created queue 5 and tracked the texture-conversion candidates without the previous eviction limit. It reached offline GameChat initialization and created blank camera storage; native-image initialization then rejected the camera handle or device. The worker called svcBreak at SDK +0x1a4540, with MAIN return site +0xd3243c. No guest draw or menu is certified.

Physical memory: sampled peak 1,489 MiB, minimum free 1,795 MiB, final 1,374 MiB used and 1,910 MiB free. Final counts include 847 IPC requests (2 failed), 35 thread-creation SVCs, 28,297 live textures and 1,664 live buffers in pools 8 and above. These are initialization metrics, not gameplay memory or FPS.

## Verified layout

The supplied SDK and previously supplied MAIN were decompressed locally, and all three segment hashes for each matched their NSO headers and the build identities in the physical logs. The private binaries are not included here. The SDK's native-image builder setters and corresponding getters identify the following byte layout:

| Field | Offset | SDK setter RVA |
| --- | --- | --- |
| Device | 0x00 | 0x6bb070 |
| Handle | 0x08 | 0x6bb090 |
| Permission | 0x0c | 0x6bb0a0 |
| Format | 0x10 | 0x6bb0b0 |

The previous runtime reversed handle and format. SDK SetDefaults at +0x6bb080 clears the three 32-bit fields but preserves the device. MAIN +0xd32270 creates three 384x216 frames, sets format 0x38 and permission 1, supplies the handle of each frame, then checks native image and texture initialization. The old struct would interpret 0x38 as the handle rather than a live token. Correct the layout rather than bypass the result check or replace already-working SDK setters. A host synthetic reproducer of these byte writes failed for the old layout and passed for the corrected layout. The committed regression extends the existing GameChat handle test. Full host CI, Switch cross-build and the next console run remain pending at submission.

MAIN +0x69c054 through +0x69c078 also identifies two conditions in the earlier wait loop: a pointer at offset 0x120 in the object referenced by the current state at offset 0x38, and a word at offset 0x50 in that current state. The loop continues while both are zero. Their semantic names and all writers are not yet established.

The next physical run must show successful native-image resolution and texture creation without the worker abort; reuse the existing pack and six RomFS parts. Unknown handles remain errors. The pool-address issue and complete shader coverage remain separate work.

Behavioral cross-checks: [mkw-recomp native images](https://github.com/adriadam10/mkw-recomp/blob/8bd338a45dbf8df1645397f0fa403c5ed8fa1c6e/runtime/gfx/nvn/procs/nvn2.c) and [nxnative native-image support](https://github.com/seedds/nxnative/commit/ad038e4ef30aa5a4a1db6620d11d5bce0e8f6497). The layout correction follows the supplied SDK rather than importing those implementations.
