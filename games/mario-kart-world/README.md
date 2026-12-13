# Mario Kart World 1.8.0 profile

This directory contains the versioned Ounce2NX profile identity for Mario Kart World 1.8.0.

- profile.ini stores the Ounce2NX application title ID. Keep it unchanged after installing or creating save data.
- versions/917504/version.ini pins the five full 32-byte NSO Build IDs for main, rtld, sdk, subsdk0 and subsdk1.
- versions/917504/nvn_sdk.inc selects NVN2 231.39 for that SDK's full Build ID.
- The exact 917504 profile has an eight-word offline USB camera compatibility patch. It omits the optional unsupported camera context and creates a real local SDK notification event, retaining the failure path. No visual-quality patch, assembly cave or replacement shader is enabled.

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

The five IDs were transcribed from the sanitized local inventory report. The host workflow at https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/48183542745 passed six synthetic tests of the verifier; those fixtures are not original game files. Actual local deep preflight and physical guest execution subsequently passed; see [hardware report](../../docs/mkw/first-boot-2026-12-10.md). Full shader pack and gameplay remain pending.


## First Real Boot: guarded experimental loader probe

The version 917504 profile now explicitly requires lazy heap setup (9728 MiB virtual reservation, 64 KiB chunks); failure stops boot instead of falling back to the real heap. No assertion of physical RAM capacity. Mesh replay is not enabled. No visual-quality patch is assumed effective.

On Linux or WSL, set `exefs` in the ignored `local.ini` to the original ExeFS directory with its sibling `romfs/`. Use your own console keyset locally. Build the runtime and experimental title with:

~~~bash
source scripts/env.sh
make mkw-first-boot
~~~

`make mkw-first-boot` verifies all 15 NSO segment hashes and the Switch 2 NPDM, builds just the game runtime and packages the experimental title. To reuse the CI artifact for the same commit, verify it with `sha256sum -c SHA256SUMS` in the artifact directory and run `O2N_RUNTIME_NSO=/absolute/path/to/o2n-game.nso make mkw-first-boot` from the checkout. Packaging uses `npdmtool`, `nacptool` and `hacbrewpack`; build the latter with `scripts/build-hacbrewpack.sh` if needed.

The new read-only preflight requires all five actual NSO IDs, the matching Product.180 marker, distinct title ID, selected numeric version and the guarded memory configuration. It optionally validates conventional pack headers, bounds, DKSH types, part ordering and fix precedence without loading the whole pack. Loader-only mode permits an absent or incomplete pack; no usable image is expected. The existing 16-entry isolated pixel pack is not a full conventional pack. For a graphics probe, add `--graphics --inventory <private-extract>/shaders.tsv` to the preflight command; this checks coverage of the provided inventory only, not completeness of original extraction or semantic correctness.

For the full conventional shader build (in parallel):

~~~bash
make shader-tools
external/shader-venv/bin/python3 -I tools/shaders/o2n_shextract.py --expect-main d00e4f399e411d0613aa8d26b1c02fef00000000000000000000000000000000 <exefs> <romfs> <private-extract>
python3 -I tools/shaders/o2n_shbuild.py --profile games/mario-kart-world --pack <private-pack>/shaders.pack <private-extract> <private-work>
~~~

Retain failed.txt and extraction counters privately; review the actual NDSR member. Do not discard errors or substitute the isolated mesh fragment pack for the complete conventional pack.

For existing conventional DKSH files and reflection, regenerate the pack with the updated writer to preserve bank 24 bindings. Use the corresponding runtime for NVN2 graphics and compute push constants. Deferred push methods still need implementation and the immediate path still needs a console run.

Add `--hmma-candidates` to the same shader build to retry compute shaders that hit UAM's TGSI temporary limit. Check `<private-work>/hmma-candidates/candidates.json` for the candidate hashes and resource usage. The experimental DKSH files stay outside the conventional pack pending numerical validation on Maxwell.

Build the packed image from the same sibling RomFS, then stage the assets and the experimental title in a single transfer. Keep the title closed during transfer.

~~~bash
python3 -I tools/host/o2n_romfs_image.py build /absolute/path/to/romfs private/mkw-packed --version 917504
python3 -I scripts/sdftp.py --via /path/to/sd push-mkw-first-boot private/mkw-packed
~~~

The transfer verifies the local ExeFS and RomFS image, checks the SD copy of the image, prepares the game with system clocks and boot logging, and copies the installer last. It accepts an existing identical packed image on retry. See the [packed RomFS format and transfer](../../docs/mkw/research/ounce2nx/romfs-implementation.md).

Install the experimental NSP from `switch/ounce2nx/install/` and launch it once. Collect the resulting log and any crash report privately:

~~~bash
python3 -I scripts/sdftp.py --via /path/to/sd pull-logs --game games/mario-kart-world
~~~

`guest execution: first SVC` identifies the first observed system call from guest code by module and offset. If the call is never reached, `last.log` provides the last completed boot checkpoint.

The owner completed actual dump verification, package generation, SHA-256-verified SD transfer and physical guest execution on 2026-12-10. The first SVC and original MAIN initialization were observed, followed by a data abort at `main+0x69c020`. See the [hardware report](../../docs/mkw/first-boot-2026-12-10.md) and [NVN2 boot analysis](../../docs/mkw/nvn2-boot-2026-12-10.md).

To audit the original words without RomFS, run `python3 -I scripts/mkw_exefs_audit.py <exefs> --profile games/mario-kart-world`. The [private worker replay](../../docs/mkw/research/native-core-budget.md#reproduction-and-limits) also uses only ExeFS.

## Update an existing installation

For the tenth candidate, replace **both the runtime and game.ini**. Keep the existing verified ExeFS, six packed RomFS parts, save and shader assets. Close the title first. Use the checkout matching the Actions ZIP with the original dump and keyset already configured locally. The ZIP contains a clean reference game.ini. Generate the SD copy from your local profile so its private options survive. The runtime rejects the ninth global hook or an incomplete worker patch set. Substitute the ZIP and SD paths below.

~~~bash
(
    set -e
    source scripts/env.sh
    runtime_dir="$(mktemp -d)"
    unzip /path/to/mkw-first-boot-runtime.zip -d "$runtime_dir"
    (cd "$runtime_dir" && sha256sum -c SHA256SUMS)
    test "$(cat "$runtime_dir/COMMIT")" = "$(git rev-parse HEAD)"
    O2N_RUNTIME_NSO="$runtime_dir/o2n-game.nso" make mkw-first-boot
    python3 -I scripts/sdftp.py --via /path/to/sd push-nsp games/mario-kart-world
    python3 -I scripts/sdftp.py --via /path/to/sd push-ini games/mario-kart-world
)
~~~

The locally generated installer is `switch/ounce2nx/install/Mario Kart World.nsp`. The matching `push-ini` step writes the new worker hooks and GPU setting. Keep the previous installer and INI as a pair for rollback. The public runtime contains no game or key material.

## Install a conventional shader pack

Use the existing full-dump [shader build commands](#first-real-boot-guarded-experimental-loader-probe). Put the generated pack's absolute path in the ignored `games/mario-kart-world/local.ini` as `shader_pack = /path/to/private-pack/shaders.pack`. Stage the runtime and pack together for the next physical run. The pack command transfers the shader files associated with that path.

~~~bash
python3 -I scripts/sdftp.py --via /path/to/sd push-pack games/mario-kart-world
~~~

For this probe, look for `nn::chat::Initialize`, the queue beyond slot 4 and the first guest shader or draw. If it stalls again, retrieve `last.log` with its thread backtraces and pool diagnostics. See the [second physical boot report](../../docs/mkw/second-boot-2026-12-10.md).

## Historical camera-only update for run four

For the verified 917504 dump and runtime `cc7d76e91f9d65fa`, close the title and update only the game.ini with `python3 -I scripts/sdftp.py --via /path/to/sd push-ini games/mario-kart-world`. The existing NSP, ExeFS, RomFS and shader pack are reused. Keep the original binaries unchanged. See [the fourth boot report](../../docs/mkw/fourth-boot-2026-12-10.md).
