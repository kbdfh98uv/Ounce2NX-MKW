# Mario Kart World 1.8.0 profile

This directory contains the versioned Ounce2NX profile identity for Mario Kart World 1.8.0.

- profile.ini stores the Ounce2NX application title ID. Keep it unchanged after installing or creating save data.
- versions/917504/version.ini pins the five full 32-byte NSO Build IDs for main, rtld, sdk, subsdk0 and subsdk1.
- No game-specific patches, assembly caves or replacement shaders are enabled yet.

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

The five IDs were transcribed from the sanitized local inventory report. The host workflow at https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/48183542745 passed six synthetic tests of the verifier; those fixtures are not original game files. Actual local-dump verification, shader compilation, console execution and gameplay remain pending.


## First Real Boot: guarded experimental loader probe

The version 917504 profile now explicitly requires lazy heap setup (9728 MiB virtual reservation, 64 KiB chunks); failure stops boot instead of falling back to the real heap. No assertion of physical RAM capacity. Mesh replay is not enabled. No visual-quality patch is assumed effective.

Use the existing local toolchain on Linux/WSL and your own verified dump. The existing local.ini must select the original ExeFS. Keep its sibling RomFS and your own keyset local. Run:

~~~bash
source scripts/env.sh
python3 -I scripts/mkw_first_boot.py
make mkw-first-boot
~~~

The new read-only preflight requires all five actual NSO IDs, the matching Product.180 marker, distinct title ID, selected numeric version and the guarded memory configuration. It optionally validates conventional pack headers, bounds, DKSH types, part ordering and fix precedence without loading the whole pack. Loader-only mode permits an absent or incomplete pack; no usable image is expected. The existing 16-entry isolated pixel pack is not a full conventional pack. For a graphics probe, add `--graphics --inventory <private-extract>/shaders.tsv` to the preflight command; this checks coverage of the provided inventory only, not completeness of original extraction or semantic correctness.

For the full conventional shader build (in parallel):

~~~bash
make shader-tools
external/shader-venv/bin/python3 -I tools/shaders/o2n_shextract.py --expect-main d00e4f399e411d0613aa8d26b1c02fef00000000000000000000000000000000 <exefs> <romfs> <private-extract>
python3 -I tools/shaders/o2n_shbuild.py --profile games/mario-kart-world --pack <private-pack>/shaders.pack <private-extract> <private-work>
~~~

Retain failed.txt and extraction counters privately; review the actual NDSR member. Do not discard errors or substitute the isolated mesh fragment pack for the complete conventional pack.

For packed RomFS use the existing build, host verify and staged transfer workflow in [packed RomFS implementation](../../docs/mkw/research/ounce2nx/romfs-implementation.md). Do not install or launch from incomplete transfer. Existing local movie_pack is incompatible with packed mode. After building the title and transferring the verified game modules, game.ini and assets, install the separate experimental title; launch at stock clocks and collect logs/last.log (and crash report if any) with `sdftp.py pull-logs --game games/mario-kart-world`. First acceptance is a real loader/game-entry trace, not a black-screen success. Keep Mesh activation disabled. No private data, keyset, original pack or raw logs in GitHub.

This milestone is currently source/host-preflight work only; actual dump verification, package generation, SD transfer and physical boot require the private local data and hardware. Do not mark these complete based on synthetic tests.

The guarded make target now performs the deeper ExeFS audit before packaging. It verifies all 15 original NSO segment hashes, validates the runtime's segment layout constraints and the full Switch 2 NPDM structure. For the ExeFS-only audit, run `python3 -I scripts/mkw_exefs_audit.py <exefs>`; this does not verify the sibling RomFS or create an NSP. The new boot checkpoints distinguish thread creation from accepted thread start. Public runtime binaries and their hashes are available from the `MKW first boot runtime` workflow; they still need local title packaging and verified asset transfer.
