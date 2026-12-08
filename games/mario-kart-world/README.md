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
