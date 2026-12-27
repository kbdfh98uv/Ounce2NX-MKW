# Fourth physical boot: offline USB camera context

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](final-status.md).

Build `cc7d76e91f9d65fa` from [CI](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/48645145492) confirmed the native-image builder correction: 384x216 format 0x38 resolved and real zeroed Maxwell storage was allocated. The guest then allocated pool 351 and aborted at SDK +0x1a4540, with caller chain SDK +0x46e8b8, MAIN +0xcdebf8, +0xcdc348. 28,313 live textures and 1,664 buffers (pools 8+), peak sampled physical usage 1,486 MiB, minimum sampled free 1,798 MiB, final 1,385 used/1,899 free; no failed physical maps. Only the runtime's initial black frame is certified. No gameplay or FPS claim.

## Root cause and next dependency

Re-decompressed MAIN and SDK from the owner's private ExeFS; both complete Build IDs match version.ini and all six segment SHA-256 values match their respective NSO headers. SDK +0x46e890 is the exported `nn::gs::sdk::CheckGraphicsSystemInitialized(const char*, size_t)`. It checks the SDK's own graphics-system state and aborts at +0x46e8b4 when not initialized. MAIN +0xcdebf4 calls this check, followed at +0xcdec00 by `nn::camera::sdk::CreateCameraContext`. The latter depends on unavailable Switch 2 services. Returning 0xdc4 directly from the context constructor is NOT safe: MAIN branches to its abort on any nonzero constructor result. A later camera command has a separate 0xdc4 recovery case.

The offline GameChat implementation never enters a room. The sole direct BL to the optional USB camera context initializer (+0xcdebc0) is at MAIN +0xcdc344, and the next instruction discards its return value. The following call at +0xcdc34c must still create the camera notification event at the provided pointer. Its original implementation at +0xcdc560 requests a native service event and attaches it with clear mode 1, recording the event pointer. Leaving that call unchanged after omitting context creation would dereference an absent service.

The exact 917504 profile therefore omits the optional context call and redirects the notification initialization within the existing function to the original SDK's `nn::os::CreateSystemEvent(SystemEventType*, EventClearMode, bool)` at SDK +0x164610. Clear mode 1 matches the original attach; interprocess=false selects a real in-process SDK event (no fabricated kernel handle). The existing prologue, duplicate-event check, result storage, failure abort at +0xcdc5e8, success bookkeeping at +0xcdc5d0 and epilogue are preserved. No blanket SDK check override, fake success, or svcBreak suppression.

Behavioral reference: [mkw-recomp 1.8.0 camera entry and event dependency](https://github.com/adriadam10/mkw-recomp/blob/8bd338a45dbf8df1645397f0fa403c5ed8fa1c6e/recomp/patches-mkw-180.txt), [nxnative camera-service findings](https://github.com/seedds/nxnative/blob/deeec402621afe71da9770e8b51f3efbd8186f18/dm/host/hle_sf.c). The local event sequence was independently constructed against the verified original SDK and MAIN.

## Validation and deployment

All eight expected old words were verified against the hash-checked MAIN. The cross-module branch fits the observed module layout (runtime resolves its displacement); LLVM AArch64 disassembly of the replacement sequence confirms event arguments, result store and the two original control-flow destinations. Direct BL scan found one context-init caller. Full public-tree checks and Switch hardware validation remain pending at submission; no claim of tested camera-thread lifecycle beyond the existing offline model.

The installed fourth-run NSP already understands profile word/branch patches. Update game.ini only via push-ini after local identity preflight; preserve the six packed RomFS parts and shader pack. Capture the patch application and next guest checkpoint. The uninitialized pool at MAIN +0xa6f854, full shader coverage, first actual draw and gameplay are still unresolved.
