# Packed RomFS implementation — 2026-12-07

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../../final-status.md).

Implementation commit 8b097f8026a2dfdbcdbc296ed8045659d570c806. P01 packed mode has now passed actual image mount and initial guest reads on Switch V1 (2026-12-10). P02 has initial memory telemetry, but complete asset streaming, race memory and performance are not certified. See [physical report](../../first-boot-2026-12-10.md).

## Contract

Host Python 3.8+ writer (tools/host/o2n_romfs_image.py) builds the canonical 0x50-byte standard RomFS header, 0x200 file partition, aligned payloads, parent/sibling and hash tables. Metadata lives on PC during construction; source file data streams in 1 MiB chunks, never a whole-image allocation. Each physical part is at most 0xFFFF0000 bytes, up to 64. A binary ready marker records magic O2NRFS01, numeric update, part count, total size. JSON manifest records the SHA-256 and size of each part. The manifest is integrity metadata, not a signature or proof of game identity. The user must verify the dump and keep it stable while building.

Build output to a fresh directory outside the input tree (prefer private/). Verify it on PC. Copy its contents to the selected version's romfs/.o2n-packed directory. On FAT32 there is no need for a giant temporary full image. Copy into a staging directory outside romfs first and rename into place only once every part has been verified. Do not launch the game during transfer. Do not overwrite a mounted or active image.

```sh
python3 tools/host/o2n_romfs_image.py build /path/to/dump/updates/917504/romfs private/mkw-packed --version 917504
python3 tools/host/o2n_romfs_image.py verify private/mkw-packed
```

The SD destination, once the real profile has folder mario-kart-world:
`switch/ounce2nx/games/mario-kart-world/updates/917504/romfs/.o2n-packed/`.
Its contents: 0, 1, ...; ready; manifest.json. Keep local extracted RomFS for shader extraction. No loose assets need to be duplicated on SD. Use a new runtime/title build (make app, then normal profile workflow); upstream prebuilt releases do not have this backend.

## Runtime

- boot.c selects packed mode when marker directory is present; rejects mismatched ExeFS version, profile romfs_hide or a present movies.pack. Invalid packed image stops boot, no silent fallback. Loose mode unchanged when marker absent.
- romfs_boot.c checks ready, count/total, numbered parts, exact part sizes, canonical header bounds, raw read vs libnx header read; closes opened objects on failure. It then publishes the existing IStorage callback.
- romfs_io.c uses immutable part handles, existing raw IFile::Read (no shared cursor, no per-file allocation), 4 MiB maximum per raw request, partial-read loop and aggregate timing/byte counters. Per-file statistics are not available in packed mode.
- Runtime validates layout and length, not full SHA-256 of every part at boot. Verify on PC after copy; same-size corruption is not guaranteed to be detected by the console.
- No heap expansion, no file-count array or directory scan of game assets on packed path. Actual peak resident memory, guest metadata allocation, SD latency and concurrent IPC behavior remain unmeasured.
- Initial version supports a stable loose input tree, not pre-split source files, symlinks, romfs_hide, movie overlays or direct NUP. Extract NUP locally first. No changes to upstream profiles, runtime shader code or game patches.

## Host evidence

Linux x86-64 cc -O2; 4 unittest methods passed in 5.102 s on the local copies of host writer, portable C implementation and header. Verified Git blob IDs: writer daf460e2d9ba15052123f07a7447a6118c08c231, romfs.c ae8086fd4133d2dbf5e72c73fe52994c184352ff, romfs.h 2c756aa8bab9f24914ee57d7984499ba255be6ea. Tests reproduce:
```sh
python3 tests/romfs/test_packed.py
```
- 210000, 250000, 500000 synthetic files: successful metadata layout, not actual files on SD.
- Small real tree (UTF-8 name, empty file and empty directory): identical header and all metadata bytes to original C builder; exact original payloads.
- Host SHA-256 rejects modified part; missing part rejected.
- Multipart stream tested using 1024-byte mock part limit; C part-offset helper checked at real 0xFFFF0000 boundaries and EOF, logical offsets >4 GiB. No physical >4 GiB image written.
- C header bounds reject truncated/extra size, overlapping tables and overflowing fields.

No devkitPro in local test environment. Switch-specific romfs_boot.c/romfs_io.c/boot.c have not been compiled or executed. Next: full cross-build and actual Switch mount/read, real multi-GiB image, short reads and simultaneous requests, legacy profiles, memory telemetry. Do not mark P01/P02 verified until these pass.

## Transfer command

Once the verified game profile exists, use the existing card tool:

```sh
python3 -I scripts/sdftp.py --via /path/to/card push-romfs-image games/mario-kart-world private/mkw-packed
```

The command checks dump module identity against profile, numeric image version and incompatible options. It verifies the local image and performs full SHA-256 checks for every transferred file in a sibling staging directory, then renames to romfs/.o2n-packed. It refuses to replace an existing active packed image or movies.pack, and refuses unexpected staging files. Keep the game closed; if the card backend cannot rename folders use manual copy and verify before launch. Existing push-romfs refuses to upload loose assets over active packed mode. Does not delete old loose assets or existing active data. GUI automation not integrated yet.

LocalCard temporary-directory smoke test passed: copied and verified synthetic 600-byte image, staging disappeared, final manifest verification passed, repeat publish refused, wrong version refused. FTP/MTP remain untested; actual FAT32 SD transfer and initial physical guest reads subsequently passed.

## Actual hardware result — 2026-12-10

The owner built 206,202 files and 124 directories (including root), 23,500,548,960 bytes, six parts (five 4,294,901,760-byte parts and one 2,026,040,160-byte part). Host verification and all SD copy SHA-256 checks passed. The runtime mounted the image with no loose walk and guest IStorage reads returned success for the header, metadata and a file-region read. This verifies early serving, not exhaustive cross-boundary, concurrent, failure or race asset tests. See [report](../../first-boot-2026-12-10.md).
