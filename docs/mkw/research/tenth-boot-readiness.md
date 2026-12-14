# Switch V1 readiness for MKW 1.8.0, run ten

**Decision as of 2026-12-14.** The host checks support preparing the
experimental title. The complete private installation, maximum simultaneous
thread count, peak RAM and first guest image remain unverified. Run nine is
the latest physical evidence. This review changes host checks and tests.
It leaves the guest patch plan and runtime code unchanged.

## Evidence

| Area | What passed | What remains open |
| --- | --- | --- |
| Loader and CPU | Five original 917504 modules, 15 segment digests, 15 patch sites and the original Switch 2 NPDM passed. The rewriter visited 14,412,728 aligned words. Both CI binaries at [59413ab](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/49292460041) had identical NSO bytes. | The Cortex-A57, actual OS scheduling, timing and unvisited code paths still need physical evidence. |
| [Ninth abort](native-core-budget.md) | The original initializer with the obsolete hook left three of five rows empty. The third pointer at displacement `0x110` reproduced the recorded null at `MAIN+0x5d01c4`. The candidate fills all five rows. All four observed GPU pools exceeded the 64 KiB sharing limit. | The corrected path has only run under host instruction replay. Subsequent pool sharing under real pressure remains unmeasured. |
| Workers | Six logical lanes remain available. Each matching pool construction saves three thread creation requests. All 1,536 mask cases and 360 cooperative schedules passed, including dependencies, exactly-once callbacks and completion signals. | Boost left the limit at 96. The three call sites do not imply nine free slots at peak. Video can require a decoder worker and a notifier even with one libvpx thread. |
| Memory | Run eight reclaimed 46 MiB and still had only 140 MiB free at its last sample. Run nine stopped earlier with 447 MiB used. Its three 3840×2160 window textures occupied 95 MiB despite the 1280×720 setting. | The kernel reported 3,285 MiB total. The 9,728 MiB lazy reservation is virtual. Committed heap, system resources, stacks, video surfaces, GPU pools and queue scratch compete for physical memory. Avoid double-counting aliases. |
| Horizon and SDK | Run nine continued after `IApplicationFunctions` command 321 returned `0x1ba0a`. It read the six-part packed image. The [current video path](sdk21-native-video.md) matched 77 SDK entries and decoded two synthetic VP9 frames on linked ARM64 code with mocked services. | The command remains unsupported. Camera and GameChat paths are for offline operation. Full media playback, input, save operations and other later IPC are unverified. |
| [NVN2](../nvn2-surface-audit.md) | Rechecking the 731-name catalog found 340 runtime and 205 state registrations, 4 aliases, 2 native CPU forwards and 1 special resolver. Original deferred-handle and compute tests passed. | 137 Switch 2 stubs, 33 ignored calls, 8 unsupported commands and 1 missing route remain. Seven stubs have indexed MAIN references, including shading-rate, color reduction and geometry mode. Registration and references cannot establish execution. Deferred buffer ranges, deferred pushes and game Task/Mesh replay remain open. |
| [Shaders](pr1-menu-integration.md) | All 40 MAIN modules and 45 input pairs passed host checks. Run nine loaded 3,893 shaders. | The earlier private inventory had 11,539 conventional keys. The two counts cannot establish coverage of the first frame. Recheck the complete extraction, key collisions, failures, compiler receipt, fix pack and active storage table together. |

## Host checks added after reproducing false passes

1. The former deep check could accept zero patches or a different replacement
   instruction because it examined only the original words supplied by the profile.
   It also accepted a different guest program ID. With the original ExeFS and
   a synthetic RomFS marker in a temporary fixture, the revised check accepted
   the reviewed profile and rejected all nine mutations. The marker test gives
   no evidence about the original RomFS contents.
2. The [reviewed fingerprint](../../../games/mario-kart-world/versions/917504/first-boot.json)
   covers the generated reference game.ini, including 96 cave words. Private
   clock selection is normalized for this comparison. A review of any intended
   profile changes must precede a fingerprint update. Do not derive the
   expected value from the file under test.
3. Bundle verification checks the manifest, checkout commit, compiler ID,
   reference game.ini and all three NSO segments. The optional installer
   check matches the NSP hash, runtime hash and title ID in its local build
   receipt. Trust the archive source separately. A receipt cannot inspect
   a title already installed on the Switch.
4. A test changed one byte between sampled regions in a 10 MiB shader
   fixture. The former transfer skipped it. MKW now compares whole pack
   parts and the fix pack by SHA-256. A stale storage override stops staging
   without deleting the previous table. Empty parts, excessive binding
   counts and scratch beyond the available queues fail preflight.

## Data protection and remaining checks

The packaging path regenerated NPDM and NACP locally with the real host
tools up to the packaging step. The application ID, save owner and presence
group matched the profile and differed from the original guest. Reusing this
ID reuses the title's existing save. The [permissions](../../../config/game.npdm.json)
include broad filesystem and service access. A different title ID provides
no sandbox. Use trusted inputs, a separate save backup and offline operation.
Keep the previous installer, INI, settings and shaders together for rollback.
Rolling back binaries cannot undo writes to a save.

The private six-part image (23,500,548,960 bytes in run nine), current
shader pack, completed NSP and SD contents were unavailable for this review.
Follow the [guarded staging procedure](../../../games/mario-kart-world/README.md#first-real-boot-guarded-experimental-loader-probe)
and the [inventory check](../../../games/mario-kart-world/README.md#install-a-conventional-shader-pack)
before relying on an installed build. A transfer can be interrupted between
files. Keep the title closed during staging, verification and rollback.

The next meaningful evidence is a trace past both previous stops with live
thread and RAM samples. A first game-rendered frame requires a guest window
draw, a completed presentation of that window and matching visible content.
Check the fenced source samples, skipped draws and shader failures. The
launcher, a clear, video alone, an overlay or a rising present count cannot
establish this result.
