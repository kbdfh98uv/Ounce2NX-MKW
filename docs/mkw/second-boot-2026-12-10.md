# Second physical boot on Switch V1

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](final-status.md).

The console ran build `d46c2f55803cb50c` from the [NVN2 231.39 artifact](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/48621277095/artifacts/16440953256). MAIN queried NVN2 major `231` at `+0xdd0878` and minor `39` at `+0xdd088c`, passed the previous data abort and initialized a 1280×720 swapchain with three textures. The final status was 35 guest threads created, 87,936 SVC calls and 851 IPC calls. The sampled peak was 1,472 MiB of physical memory used, with 1,812 MiB free at that sample and no failed physical maps. The game stayed on a black screen. See the [first abort analysis](nvn2-boot-2026-12-10.md).

## Initialization worker waiting for GameChat

The main thread repeatedly slept for 10 ms after `main+0x69c078`. A worker stopped making CPU progress with `SendSyncRequest` at `sdk+0x1826f0`. The SDK's dynamic symbols and the instructions at the return sites identify the following chain.

| Return offset | Function or call site |
| --- | --- |
| `main+0xd321c4` | MKW calls `nn::chat::Initialize` |
| `sdk+0x6bbd84` | `nn::chat::Initialize` |
| `sdk+0x6bc390` | `nn::chat::detail::InitializeUserService` |
| `sdk+0x6bc88c` | `nn::chat::detail::CreateUserServiceByHipc` |
| `sdk+0x6bcb54` | Internal GameChat service factory returning from the SM request |
| `sdk+0x1826f0` | `nn::sm::GetServiceHandle` sending the request to SM |

`chat:u` is a Switch 2 service. On Switch V1 the service lookup did not return, leaving that worker in initialization. The GPU had no queued slices left and reported zero draws at both stall captures. The SDK, RTLD and both subsdks matched their profile IDs and passed all 12 segment hashes in the host audit. The Switch 2 NPDM also passed. The supplied MAIN exceeded the workspace's per-file transfer limit, so the exact readiness field polled by MAIN remains to be identified. The call site and `chat:u` dependency agree with the independently reverse-engineered MKW 1.8.0 startup. [mkw-recomp GameChat](https://github.com/adriadam10/mkw-recomp/blob/8bd338a45dbf8df1645397f0fa403c5ed8fa1c6e/runtime/sdk/ov/ov_chat.c) · [Nxnative SDK 21 findings](https://github.com/seedds/nxnative/commit/ad038e4ef30aa5a4a1db6620d11d5bce0e8f6497)

The runtime presents the Switch V1's offline state at the SDK interface. `IsChatting` is false and room attachment uses the game's own `CreateSystemEvent` to create an in-process, unsignaled event through the SDK's normal wait and destruction APIs. Its actual result is returned to the caller. MKW also creates native camera textures during startup. Camera storage supplies distinct opaque frame handles that expire on finalization. The SDK's native-image builder writes its own fields at the verified offsets. Native-image initialization resolves the handle and allocates a zeroed Maxwell texture of the requested dimensions and format. Allocation errors propagate as failures. The NVN texture table preserves the allocation for queued users and destroys it on retirement. [MKW native image call sites](https://github.com/adriadam10/mkw-recomp/blob/8bd338a45dbf8df1645397f0fa403c5ed8fa1c6e/runtime/gfx/nvn/procs/nvn2.c)

## NVN limits and shader coverage

- The fifth concurrent queue was rejected by the four-slot limit. The runtime provides eight slots and creates Deko3D command and scratch memory for each queue as the guest requests it.
- Device-info item `0x18` is the recommended shader scratch multiplier. A zero answer preceded the game's zero-byte pool allocation. The GM20B returns `2 × 128 = 256` for this item and `2` for the minimum multiplier (`0x17`). The physical log already identified the same SM and warp counts. [SDK device-info reference](https://github.com/adriadam10/mkw-recomp/blob/8bd338a45dbf8df1645397f0fa403c5ed8fa1c6e/runtime/gfx/nvn/procs/nvn2_devinfo_180.inc)
- The `pool 0` buffer-address message meant the runtime had no valid pool slot. The new message identifies the requesting module and distinguishes a null or uninitialized object from a valid pool with no mapping. The exact caller for the observed request remains open.
- The CPU-visible texture-conversion list evicted 24,053 candidates at its 4,096-entry limit. Each live texture slot now holds its conversion state. Alias checks and flushes walk the affected pool and finalization unlinks its records. The texture allocator resumes searching at the first possible free slot as the table grows. The separate 20-bit descriptor registry allocates pages on demand, preserving registrations above the old 24,576-id working capacity.
- The physical run lacked `shaders.pack`. The available AGL input yielded an 11 MiB private pack with 3,893 modules, including all 483 vertex and 3,300 pixel keys, plus 110 of 141 compute keys. The remaining 30 NDSR compute keys hit the TGSI limit and have experimental HMMA candidates. One other compute key failed in GLSL emission. Remaining RomFS archives and Maxwell validation are needed for game-wide coverage. See the [shader build and transfer commands](../../games/mario-kart-world/README.md#install-a-conventional-shader-pack).

## Verification

The host regressions include camera handle lifetime and the no-chat state. A host harness exercised the runtime's texture tracking with 29,000 registrations and checked pool-local flush selection, unlinking and teardown under ASan/UBSan. The profile, CPU, memory, shader, Mesh and packed RomFS regressions passed. The Switch cross-build succeeded. The next physical run can reuse the installed RomFS while staging the new NSP and the private shader pack together.
