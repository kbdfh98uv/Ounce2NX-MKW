# Mario Kart World 1.8.0 profile

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../../docs/mkw/final-status.md).

This directory preserves the historical versioned Ounce2NX profile identity for Mario Kart World 1.8.0. It is not a supported release. The later [22 December memory report](https://github.com/kbdfh98uv/Ounce2NX-MKW/blob/e9734ec7ae29da9b727db8ec9f679a2b2402acfb/docs/mkw/research/memoria-2026-12-22.md) on `windows-native-support` records five console logs. In the final run the owner reported seeing the loading screen; the log recorded 272 presentations, approximately 287 MiB of free process memory, and a graphics-driver memory failure. That is not proof of the menu, a playable race, stable performance or correct rendering. Subsequent experimental changes on that branch were not tested on physical hardware; they were not merged into `main`.

- profile.ini stores the Ounce2NX application title ID. Keep it unchanged after installing or creating save data.
- versions/917504/version.ini pins the five full 32-byte NSO Build IDs for main, rtld, sdk, subsdk0 and subsdk1.
- versions/917504/nvn_sdk.inc selects NVN2 231.39 for that SDK's full Build ID.
- The 917504 profile includes ten camera patches, eleven worker hooks and two output dimensions for 1280×720. The camera path omits the optional USB context and creates a real local SDK notification event with error handling. Two guards (10 additional words) preserve the original unavailable-camera paths for mode checks and open. The [worker code](../../docs/mkw/research/native-core-budget.md) uses 195 words in the assembly cave. It preserves the global six-lane topology and keeps the caller on one logical lane throughout a reduced batch. Each participant in a reduced pool has room for the paired batch, with a minimum of 64 entries. The earlier 169-word profile can lose deliveries above 65 and must stay paired with its old runtime for rollback only. The profile enables no replacement shaders.
- [Physical run twelve](../../docs/mkw/research/boot-12.md) confirmed at least 256 NVN presentations and a nonuniform game image before memory exhaustion. The menu and racing remain unverified. [Inspect a local runtime log](tools/inspect_boot.py) to distinguish the game texture from the initial clear.
- [Physical run eleven](../../docs/mkw/research/boot-11.md) reached 2,049 draws before a null camera context. The next experimental build also protects multipart reads during reclaim and limits extra backing of small GPU-only pools to 512 KiB across the launch. That run ended before the first confirmed game frame.
- [Physical run ten and the experimental update](../../docs/mkw/research/boot-10.md) cover the out-of-memory stop, output size and deferred GPU mappings. The six verified RomFS parts and shader pack remain compatible. Pair the new NSP with its matching game.ini. Keep the title closed during preparation. Preserve the previous installer, settings, shader files and game.ini together, and keep a separate backup of save data.
- Keep backup folders outside `switch/ounce2nx/games/`. The launcher refuses multiple game.ini files naming the same title. The [installed profile](versions/917504/first-boot.inc) requires matching 917504 ExeFS and RomFS updates and the reviewed executable patch plan for this title ID. The preflight checks the NPDM thread capability before packaging.

## Verify a local dump

The sanitized inventory in ../../docs/mkw/research/local-inventory-180.md is a report from the owner's local analysis, not a fresh scan performed by CI. Run the verifier against the original matching ExeFS and its sibling RomFS before packaging:

~~~bash
python3 -I scripts/verify_mkw_identity.py /path/to/exefs
~~~

The verifier checks the numeric profile version, the committed Build ID table, the five NSO headers, the game program ID in main.npdm, and the Product.180 RomFS marker under System/Resource. It does not infer the update number from the source folder name; this matters because the supplied dump was stored under a directory named base.

To use the profile locally, copy games/local.ini.template to games/mario-kart-world/local.ini, set its exefs path, then run the verifier above. local.ini and all dump data must remain untracked.

After identity verification, the normal packaging command is:

~~~bash
make game PROFILE=games/mario-kart-world
~~~

Packaging requires the normal Ounce2NX toolchain and the user's own keyset. A successful package build is not proof that MKW boots or is playable on Switch 1.

## Evidence boundary

The [run ten verification report in Spanish](../../docs/mkw/research/arranque-10-verificacion.md) covers the worker regression, the packaged runtime and the limits of the private host replay.

The five IDs were transcribed from the sanitized local inventory report. The host workflow at https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/48183542745 passed six synthetic tests of the verifier; those fixtures are not original game files. Actual local deep preflight and physical guest execution subsequently passed; see [hardware report](../../docs/mkw/first-boot-2026-12-10.md). Full shader pack and gameplay remain pending.


## First Real Boot: guarded experimental loader probe

The version 917504 profile now explicitly requires lazy heap setup (9728 MiB virtual reservation, 64 KiB chunks); failure stops boot instead of falling back to the real heap. No assertion of physical RAM capacity. Mesh replay is not enabled. No visual-quality patch is assumed effective.

On Linux or WSL, set `exefs` in the ignored `local.ini` to the original ExeFS directory with its sibling `romfs/`. Use your own console keyset locally. Build the runtime and experimental title with:

~~~bash
source scripts/env.sh
make mkw-first-boot
~~~

`make mkw-first-boot` verifies all 15 NSO segment hashes and the Switch 2 NPDM, builds just the game runtime and packages the experimental title. To reuse the CI artifact for the same commit, verify it with `sha256sum -c SHA256SUMS` in the artifact directory and run `O2N_RUNTIME_NSO=/absolute/path/to/o2n-game.nso make mkw-first-boot` from the checkout. Packaging uses `npdmtool`, `nacptool` and `hacbrewpack`; build the latter with `scripts/build-hacbrewpack.sh` if needed.

The read-only preflight checks all five NSO IDs, the actual guest program ID, a Product.180 marker, a distinct title ID and the selected numeric version. With `--deep` it also checks the generated game.ini against [the reviewed build](versions/917504/first-boot.json). The comparison resets only the private clock selection. Intentional changes to the title, memory, GPU settings, replacement words or cave require review before updating this reference. The marker alone cannot verify the RomFS contents.

Loader-only mode accepts an absent or incomplete conventional pack. For graphics, add `--graphics --inventory <private-extract>/shaders.tsv`. The verifier checks the supplied keys and stages, DKSH headers, resource limits, queue scratch, part ordering, fix precedence and the storage table. It cannot establish whether extraction was complete or the translated shaders draw correctly. The isolated pixel pack lacks the required stages.

For the full conventional shader build (in parallel):

~~~bash
make shader-tools
external/shader-venv/bin/python3 -I tools/shaders/o2n_shextract.py --expect-main d00e4f399e411d0613aa8d26b1c02fef00000000000000000000000000000000 <exefs> <romfs> <private-extract>
python3 -I tools/shaders/o2n_shbuild.py --profile games/mario-kart-world --pack <private-pack>/shaders.pack <private-extract> <private-work>
~~~

For version 917504 the builder reads [shader-maxregs.txt](versions/917504/shader-maxregs.txt) automatically. The DrivePassShaderDefault fragment shader needs a register limit of 200 with the tested UAM. An explicit `--maxregs` file overrides individual limits. This only affects offline shader compilation. See the [combined inventory and remaining failures](../../docs/mkw/research/inventario-11581.md).

Retain failed.txt and extraction counters privately; review the actual NDSR member. Do not discard errors or substitute the isolated mesh fragment pack for the complete conventional pack.

Recompile the conventional shaders after updating UAM. Repacking existing DKSH alone cannot change generated code. The current writer preserves bank 24 bindings. Use the corresponding runtime for NVN2 graphics and compute push constants. The [deferred texture and image bindings](../../docs/mkw/research/nvn-deferred-handles.md) and [queue-local compute constants](../../docs/mkw/research/compute-constants.md) use the same pack format. Deferred buffer ranges and deferred push methods still need implementation. Hardware behavior remains unverified.

Add `--hmma-candidates` to the same shader build to retry compute shaders that hit UAM's TGSI temporary limit. Check `<private-work>/hmma-candidates/candidates.json` for the candidate hashes and resource usage. The experimental DKSH files stay outside the conventional pack pending numerical validation on Maxwell.

Build the packed image from the same sibling RomFS, then stage the assets and the experimental title in a single transfer. Keep the title closed during transfer.

~~~bash
python3 -I tools/host/o2n_romfs_image.py build /absolute/path/to/romfs private/mkw-packed --version 917504
python3 -I scripts/sdftp.py --via /path/to/sd push-mkw-first-boot private/mkw-packed
~~~

For a prebuilt Actions runtime, append `--bundle "$runtime_dir"` to `push-mkw-first-boot` to check the local NSP receipt before any SD changes. The transfer verifies the local ExeFS and RomFS image, checks the SD copy of the image, prepares the game with system clocks and boot logging, and copies the installer last. It accepts an existing identical packed image on retry. An existing card pack requires a local source for verification. Keep the title closed if staging is interrupted. See the [packed RomFS format and transfer](../../docs/mkw/research/ounce2nx/romfs-implementation.md).

### Check the staged files without writing to the card

For the original-image candidate, staging and readback compare the packed
RomFS with the loose `romfs/` next to the selected ExeFS. Both passes stream
the loose files and reconstruct the canonical header, padding, tables and part
hashes without storing another image. Keep the source tree stable. An
intentional compact image belongs to the separate activation procedure below.
The generic image verifier still supports checking that image on its own.

With the title closed, use the local NSP and its receipt, the extracted
Actions bundle for this checkout and the same packed directory used for
staging. For a check of conventional shader coverage include the private
extraction inventory.

~~~bash
python3 -I scripts/sdftp.py --via /path/to/sd check-mkw-first-boot private/mkw-packed \
    --bundle "$runtime_dir" --inventory /path/to/private-extract/shaders.tsv
~~~

Omitting `--inventory` checks the loader files and compares any selected
shader files without certifying inventory coverage. With the inventory, the
check requires VS, PS and CS, every supplied key and stage, and a matching
compiler receipt. The receipt cannot establish the compiler used for a
separate fix pack. Check any warnings. A partial extraction may still cover
every key in the supplied list.

Readback expects the exact system-clock INI produced by `push-mkw-first-boot`,
the active numeric update, boot logging and the staged installer. It rejects
stale shader parts, conflicting update folders and missing files. It leaves
parked folders and prior settings untouched. Over USB the host can need space
for a temporary copy of the largest part. A positive result describes the SD
files at the time of checking. It cannot verify the installed title, save
contents or successful execution.

### Physical evidence

Install the experimental NSP from `switch/ounce2nx/install/` and launch it once. Collect the resulting log and any crash report privately:

~~~bash
python3 -I scripts/sdftp.py --via /path/to/sd pull-logs --game games/mario-kart-world
~~~

`guest execution: first SVC` identifies the first observed system call from guest code by module and offset. If the call is never reached, `last.log` provides the last completed boot checkpoint.

The owner completed actual dump verification, package generation, SHA-256-verified SD transfer and physical guest execution on 2026-12-10. The first SVC and original MAIN initialization were observed, followed by a data abort at `main+0x69c020`. See the [hardware report](../../docs/mkw/first-boot-2026-12-10.md) and [NVN2 boot analysis](../../docs/mkw/nvn2-boot-2026-12-10.md).

To audit the original words without RomFS, run `python3 -I scripts/mkw_exefs_audit.py <exefs> --profile games/mario-kart-world`. The [private worker replay](../../docs/mkw/research/native-core-budget.md#reproduction-and-limits) also uses only ExeFS.

## Update an existing installation

For the tenth candidate, replace **both the runtime and game.ini**. Keep the existing verified ExeFS, six packed RomFS parts and save. Preserve a backup of the old shader assets. To benefit from the [PR #1 compiler fixes](../../docs/mkw/research/pr1-menu-integration.md), rebuild the private pack with UAM `cb4b40da7dfd5490` and verify its inventory. The optional compact image is a separate experiment. Close the title first. Use the checkout matching the Actions ZIP with the original dump and keyset already configured locally. The ZIP contains a clean reference game.ini. Generate the SD copy from your local profile so its private options survive. The runtime rejects the ninth global hook or an incomplete worker patch set. Substitute the ZIP and SD paths below.

~~~bash
(
    set -e
    source scripts/env.sh
    runtime_dir="$(mktemp -d)"
    unzip /path/to/mkw-first-boot-runtime.zip -d "$runtime_dir"
    (cd "$runtime_dir" && sha256sum -c SHA256SUMS)
    test "$(cat "$runtime_dir/COMMIT")" = "$(git rev-parse HEAD)"
    O2N_RUNTIME_NSO="$runtime_dir/o2n-game.nso" make mkw-first-boot
    python3 -I scripts/mkw_first_boot.py --bundle "$runtime_dir" --installer
    python3 -I scripts/sdftp.py --via /path/to/sd push-nsp games/mario-kart-world
    python3 -I scripts/sdftp.py --via /path/to/sd push-ini games/mario-kart-world
)
~~~

The installer is staged at `switch/ounce2nx/install/Mario Kart World.nsp`. The matching `push-ini` step writes the worker hooks, output dimensions and GPU setting. The receipt links the local NSP hash, title ID and runtime hash. The actual installed title remains unverified. For a full recheck of an existing SD image use the packed transfer with `--bundle` above. The two update commands alone leave existing packs, clocks and settings in place.

For this revision, the `boot profile: update 917504` line confirms the selected five build IDs, 23 patches and 205 cave words matched before loading. Check the subsequent module loading and RomFS results separately. The supervisor's `threads: sampled` and `threads: highest observed` lines report live application counts at sampling times. A burst can end between observations. Successful creation totals include threads that may already have exited.

The launcher also checks for [extra effects outside the patch table](../../docs/mkw/research/tenth-boot-readiness.md#extra-effects-outside-the-patch-table). In particular, `nvn_discard_pool` and `gpu_bisect` can remove textures or draws from a run. If the launcher reports extra hooks, resource overrides or a GPU policy mismatch, preserve the old INI outside the active games directory and regenerate it from the matching profile. Passive stall logging and the system clock selection remain available.

## Install a conventional shader pack

Use the existing full-dump [shader build commands](#first-real-boot-guarded-experimental-loader-probe). Put the generated pack's absolute path in the ignored `games/mario-kart-world/local.ini` as `shader_pack = /path/to/private-pack/shaders.pack`. Stage the runtime and pack together for the next physical run. The pack command transfers the shader files associated with that path.

~~~bash
external/bin/o2n-uam --o2n-id
python3 -I scripts/mkw_first_boot.py --deep --graphics --inventory /path/to/private-extract/shaders.tsv
python3 -I scripts/sdftp.py --via /path/to/sd push-pack games/mario-kart-world
~~~

Use a fresh output folder. Compare `pack_uam_id` against `UAM_ID` from the matching Actions archive. Read the stage counts, missing keys and warnings, including any override pack. MKW transfers verify every pack part and fix pack by full SHA-256. If an earlier `shaders.sbuf` would override a new pack without a matching local table, transfer stops and preserves that file. Back it up outside the game folder. The historical 11,539-key count is a cross-check. Rebuild incomplete extractions before relying on a graphics result. Keep real build failures visible. The [PR #1 review](../../docs/mkw/research/pr1-menu-integration.md) explains how to interpret the window draw counters and fenced grid samples.

## Optional private compact image

This opt-in experiment adapts the 1.0.0 menu and texture tools for Product.180. It leaves the original files intact. Start with a dry run in a separate host environment. Use the same ExeFS and sibling RomFS as the profile. The destination must be a new directory outside both trees.

~~~bash
python3 -m venv private/image-env
private/image-env/bin/python3 -m pip install -r games/mario-kart-world/tools/requirements.txt
private/image-env/bin/python3 -I games/mario-kart-world/tools/optimize.py /path/to/exefs private/menu-packed --menus --textures 256 --plan
~~~

Omit `--plan` to write and verify the image. The menu option halves eligible single-level BC4, BC5 and ASTC 4×4 images at 256 pixels or larger. ASTC becomes BC3 with the original UNORM or sRGB suffix. The texture option removes higher mips from eligible single-layer images. Quality can decrease. Resource table sizes must match the original allocation rule. Review the actual counts of changes, skipped layouts and size mismatches. Compressed and decoded byte deltas are file totals. Peak resident memory needs separate measurement.

Keep `--world 64` and `--distance 0.5` for separate experiments. The former targets world tile families. The latter only scales finite far-load distances of at least 1000 in recognized Product_180 BYML v7 archives. It preserves all Ratio fields. Neither is enabled by default. The tools were tested on synthetic images and still need the private full RomFS to establish useful reductions and visual correctness.

For a mounted SD with an existing packed installation and enough room for both images, close the title first. Use the first command to activate an independent verified image. Use the second only for rollback.

~~~bash
python3 -I games/mario-kart-world/tools/switch_image.py /path/to/sd --activate private/menu-packed
python3 -I games/mario-kart-world/tools/switch_image.py /path/to/sd --restore
~~~

Activation checks version 917504, part lengths and SHA-256 on both images and the staged SD copy. It parks the original under `updates/917504/romfs-original` and restores it on a failed activation rename. If power fails between renames, use `--restore` while the original is parked. A normal restore retains the other copy as `romfs-compact`. Existing backups are never overwritten. Do not combine with external movie or texture overrides. All generated images and shader assets stay private.

## Historical camera-only update for run four

For the verified 917504 dump and runtime `cc7d76e91f9d65fa`, close the title and update only the game.ini with `python3 -I scripts/sdftp.py --via /path/to/sd push-ini games/mario-kart-world`. The existing NSP, ExeFS, RomFS and shader pack are reused. Keep the original binaries unchanged. See [the fourth boot report](../../docs/mkw/fourth-boot-2026-12-10.md).
