# Switch V1 readiness for MKW 1.8.0, run ten

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../final-status.md).

**Decision as of 2026-12-16.** The host checks support preparing the
experimental title. The complete private installation, maximum simultaneous
thread count, peak RAM and first guest image remain unverified. Run nine is
the latest physical evidence. The [worker plan](native-core-budget.md#caller-migration-during-one-batch)
now keeps caller identity consistent through dispatch and join. [Pending rings](native-core-budget.md#pending-jobs-when-lanes-share-a-worker)
now use the capacity of the paired batch. The previous profile at `427067f` lost a delivery at 66 jobs in replay. The new
runtime and game.ini must be deployed together.

See the [Spanish verification report](arranque-10-verificacion.md) for the current profile fingerprint, historical comparisons, reproducible checks and remaining risks.

## Evidence

| Area | What passed | What remains open |
| --- | --- | --- |
| Loader and CPU | Five original 917504 modules, 15 segment digests, 19 patch sites and the original Switch 2 NPDM passed. The rewriter visited 14,412,728 aligned words. | The Cortex-A57, actual OS scheduling, timing and unvisited code paths still need physical evidence. |
| [Ninth abort](native-core-budget.md) | The original initializer with the obsolete hook left three of five rows empty. The third pointer at displacement `0x110` reproduced the recorded null at `MAIN+0x5d01c4`. The candidate fills all five rows. All four observed GPU pools exceeded the 64 KiB sharing limit. | The corrected path has only run under host instruction replay. Subsequent pool sharing under real pressure remains unmeasured. |
| Workers | Six logical lanes remain available. Each matching pool construction saves three thread creation requests. All 1,536 mask cases, 288 caller cases and 1,779 stress schedules passed, including dependencies, callback multiplicity and completion signals. The modeled ring storage for three example pools totals 234 KiB before allocator rounding. | Boost left the limit at 96. The three call sites do not imply nine free slots at peak. Video can require a decoder worker and a notifier even with one libvpx thread. |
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
   covers the generated reference game.ini, including 195 cave words. Private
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

## Checks on the selected SD files

The old launcher chose the first matching folder. On a synthetic card
containing `current` and `backup`, the same title ID could select the
backup. The new launcher refuses duplicate IDs and reloads the unique match
after scanning all folders. The MKW staging tools check for conflicting
owners before changing files. Keep backups outside the active games directory.

The old worker gate accepted a changed cave instruction, a moved return
target and a missing camera patch because the seven worker hooks and word
positions still existed. The [launcher check](../../../src/runtime/boot_profile.h)
now checks this installed title's actual update numbers, guest program ID,
memory mode, heap and GPU window sizes, module inventory and parsed patch
plan before allocating the module arena. The worker gate checks all eleven
hooks, the 195 positions and the guest CPU range. The host also parses the
NPDM ThreadInfo capability. Every selected NSO must request all three
hashes. The existing NSO loader checks each digest against decompressed
bytes before execution. These checks detect inconsistent files and cannot
authenticate a modified dump.

The [installed profile](../../../games/mario-kart-world/versions/917504/first-boot.inc)
is selected by the profile's title ID. Its first SHA-256 covers NUL-terminated
module names in load order, each followed by its full 32-byte build ID. Its
second covers the patch count, branch count within the cave, cave byte extent
and number of set words, then each patch and each unresolved cave branch in
order. Each entry contains its NUL-terminated module name, site offset,
old word, new word, option index, branch kind, destination offset and
NUL-terminated destination name. All numbers are little-endian 32-bit
integers. The final input is the cave through the byte extent with zero
placeholders for branches. Notes and handheld clock choices are excluded.
Review both reference files when intentionally changing the patch plan.

The [host launcher test](../../../tests/profile/test_mkw_launch.py) uses the
production INI reader, folder selection, update discovery, NPDM parser,
module layout, profile checks and segment loader. A separate local run with
the five original NSOs under ASan and UBSan accepted both the reference
and system-clock INIs. It refused run nine's INI and each of the three
mutations above. The RomFS directory was a placeholder for path discovery.
This test does not read game assets or launch the guest.

### Extra effects outside the patch table

With the original five modules and an unchanged patch table, the previous
launcher accepted a diagnostic pool discard, draw bisection, cached GPU
pools and extra entry hooks. Passing this check did not mean a later hook
would match an instruction. It did mean that a pool discard or draw filter
could invalidate a memory or first-frame measurement without changing
the patch digest. There is no evidence these settings caused run nine.

The reviewed profile now rejects extra code hooks and scene sites, hidden
resources, shader replacements, depth overrides, discarded pools and draw
filters. It also checks the GPU cache policies, submission mode, clear
optimization and timestamp units used by the reference profile. Regression
tests cover 17 individual changes and accept explicit defaults, passive
stall logging and system clocks. Other titles are unaffected. Separate
settings files, overlays, the shader pack and the contents of the RomFS
still require independent checks.

### Measuring the thread budget

The supervisor samples the application's real thread count when it observes
new guest creation requests or failures and once more at stop. The
`threads: highest observed` line is a lower bound on peak occupancy.
Short-lived threads between observations can escape detection. The sampler
uses existing resource queries, closes temporary handles and never changes
the thread limit. Failures produce an unavailable diagnostic. The test
injects failed queries, completed threads and a full 96-slot application
group. Inputs to this test are synthetic.

## Original image and active SD readback

A synthetic test staged an unrelated RomFS labeled 917504. Its part hashes
were correct for that image, even though the ExeFS came from a different
fixture. The guarded transfer now reconstructs the expected raw byte stream
from the selected loose RomFS before writing. A same-size source change
also fails. The six-part test uses a smaller part limit and checks changes
on both sides of a boundary and a renamed file. It exercises the split logic
without claiming a new 23 GB transfer.

The [read-only check](../../../games/mario-kart-world/README.md#check-the-staged-files-without-writing-to-the-card)
compares the active ExeFS, NPDM, game.ini, packed parts, manifest, ready
marker, selected shader files and staged NSP against the verified local
inputs. It checks boot logging and game entry in settings.ini. Tests
disallow card writes during this operation and cover an interrupted upload,
a parked update, competing higher versions, duplicate numeric versions and
stale compiler receipts. The historical source had 206,202 files and 124
directories. A consistent local source and image can both be incomplete.

A separate risk is `video_capture = on`. The runtime requests a 96 MiB
recording buffer if enabled. That amount is comparable to the 140 MiB
left at the eighth run's last sample. The ninth log shows recording off.
The host warns about the setting without altering it. No conclusion about
peak allocation follows from subtracting samples from different runs.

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
