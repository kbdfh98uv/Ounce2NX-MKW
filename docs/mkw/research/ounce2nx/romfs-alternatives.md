# P01/P02 — RomFS alternatives and recommendation (2026-12-07)

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../../final-status.md).

Research only: no production code changed. Reviewed the supplied Ounce2NX snapshot against fork HEAD 77b14be. Matching blob IDs: romfs_boot.c 6617cdc4f7ed9a600f001afa7721202a48cb9767; common/romfs.c 8b6ec239818d6ec159dc30948153714fd40f2c8b; loader.h ad51b98c4919133c47c40bf8048003a41b8c9765; ipc.h 625c6f8376735815bc0ea1f4a09f311dc8798456.

## Root cause

romfs_boot.c defines ROMFS_MAX_ENTRIES=32768 and allocates fixed arrays. The cap counts files (including logical split files) and empty directories, not all intermediate directories. The portable builder synthesizes parents by allocating a Node and duplicate full prefix for every component, sorting, deduplicating and freeing prefixes. Peak memory can scale with file count * path depth and total prefix length. It then emits standard RomFS hash/entry tables and file extents. The existing loose backend also allocates handles, FsFile, lazy state, path pointers and statistics proportional to entries, although only 256 regular files are preopened and 128 lazy slots exist. Split parts are opened eagerly. The per-file stats allocation is coupled to names required for lazy opens. The newlib launcher heap is **80 MiB** per loader.h, not the stale 64 MiB comment in arena.h; it also holds a 24 MiB NV transfer allocation per gfx_service.c. Do not compare host RSS directly to available Switch heap. A larger cap alone is unsafe.

## Actual host benchmark

Compiled unchanged src/common/romfs.c + util.c on Linux x86-64 using cc -O2. Synthetic inventory only; no actual files or SD calls, no guest memory. Each path has D components groupNNNN plus a 24-character-style leaf asset_NNNNNN.resource.zs. Source sizes 4096+i%2000; directory sharing differs from actual dump. Measurements include harness paths, libc, builder allocations and process baseline. Single run per case, not hardware estimates.

| Files | Depth | Directories including root | Peak RSS MiB | Metadata MiB | File extent index MiB | Build s |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 32768 | 4 | 133 | 23.24 | 1.88 | 0.75 | .033 |
| 206202 | 1 | 201 | 71.30 | 11.81 | 4.72 | .286 |
| 206202 | 2 | 408 | 92.62 | 11.81 | 4.72 | .401 |
| 206202 | 4 | 822 | 142.96 | 11.83 | 4.72 | .419 |
| 206202 | 6 | 1236 | 199.61 | 11.85 | 4.72 | .561 |
| 250000 | 4 | 951 | 173.19 | 14.34 | 5.72 | .383 |

All six builds returned 0; this bypasses the console walker and does not verify byte equivalence or hardware mount. Reproduce from repository root with a temporary bench.c:

```c
#define _POSIX_C_SOURCE 200809L
#include "o2n/romfs.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <sys/resource.h>
int main(int argc, char **argv) {
    unsigned n=atoi(argv[1]), depth=atoi(argv[2]);
    O2nRomfsEntry *e=calloc(n,sizeof *e);
    for(unsigned i=0;i<n;i++){
        char p[768]="";
        for(unsigned j=0;j<depth;j++){
            char t[40]; snprintf(t,sizeof t,"group%04u/",(i/(1000*(j+1)))%200); strcat(p,t);
        }
        char t[64]; snprintf(t,sizeof t,"asset_%06u.resource.zs",i);
        strcat(p,t); e[i].path=strdup(p); e[i].size=4096+(i%2000);
    }
    O2nRomfsImage img; char err[256]={0}; struct timespec a,b;
    clock_gettime(CLOCK_MONOTONIC,&a);
    int rc=o2n_romfs_build(e,n,&img,err,sizeof err);
    clock_gettime(CLOCK_MONOTONIC,&b);
    struct rusage r; getrusage(RUSAGE_SELF,&r);
    printf("n=%u depth=%u rc=%d dirs=%u meta=%u MiB=%.2f file_index=%.2f MiB peak_RSS=%.2f MiB time=%.3f s error=%s\n",n,depth,rc,img.dir_count,img.meta_size,img.meta_size/1048576.,img.file_count*sizeof(O2nRomfsFile)/1048576.,r.ru_maxrss/1024.,b.tv_sec-a.tv_sec+(b.tv_nsec-a.tv_nsec)/1e9,err);
    if(!rc)o2n_romfs_free(&img);
    for(unsigned i=0;i<n;i++)free((void*)e[i].path);
    free(e);return rc!=0;
}
```

```sh
cc -O2 -Iinclude bench.c src/common/romfs.c src/common/util.c -o /tmp/romfs-bench
for d in 1 2 4 6; do /tmp/romfs-bench 206202 "$d"; done
/tmp/romfs-bench 32768 4
/tmp/romfs-bench 250000 4
```

Harness is for those fixed valid arguments only, not production code.

## Alternatives

- Raise cap or heap: simplest, retains duplicate construction and runtime footprint; reject as main solution.
- Dynamic walker and compact directory trie/sorted prefix reuse: beneficial for loose mode but still scans >200k files on console and keeps per-file paths/metadata/handles unless redesigned.
- PC-prebuilt metadata + loose files: reduces builder cost, preserves editable assets but still uses many SD opens and path state.
- Paged metadata and bounded handle cache: lower memory, more complex synchronization and random SD I/O.
- Standard raw RomFS image generated offline: preferred, no per-file host path tables or walk on Switch; guest's own reader sees ordinary storage.
- Custom packed or compressed block container: potential later optimization; compressed blocks need cache/decompress CPU and verified index; not required for boot.
- Direct NUP: mkw-recomp reads raw extents but zstd files are decompressed whole on open; not a raw RomFS IStorage and therefore complex for a RAM-limited native guest.
- Hook all SDK filesystem functions: intrusive; requires matching SDK ABI and directory behavior, unnecessary because IStorage abstraction exists.
- Hide/delete assets: unacceptable as general solution; only reviewed optional per-game overrides.

## Reference evidence

nxnative snapshot dm/tools/romfs_image.py, dm/host/romfs_image.h, dm/host/hle_fs.c and dm/tools/tests/test_romfs_image.py: custom DMROMFS1 packed image, 24-byte index records, pooled names, sorted children, one descriptor, validation/reuse. Author notes 304k TOTK loose files exhausted iPhone file service. It is NOT Nintendo's raw RomFS format. Reuse ideas, not POSIX-specific host backend. mkw-recomp runtime/sdk/fs/romfs.c supports loose trees, NUP raw extents, whole zstd frame per file, NX block reads and overlays; host HLE differs from Ounce2NX. Public standard reference: https://github.com/switchbrew/switch-tools/blob/master/src/build_romfs.c and https://github.com/switchbrew/libnx/blob/master/nx/include/switch/runtime/devices/romfs_dev.h. Validate standard builder output using independent parser; review licenses before importing source.

## Preferred design, pending implementation

Generate standard uncompressed raw RomFS on PC (stream file data, no full-image malloc) from verified local extracted 1.8.0. Reuse standard build_romfs or existing portable builder on host; ensure path and byte semantics, deterministic output, checked counts/offsets, manifest with source identity, numeric version, size, hashes and builder format. Store image outside loose tree and private source data outside git. Transfer only image (avoid duplicating on SD); use single file where supported or numbered parts <4 GiB on FAT32, existing 0xFFFF0000 chunk convention. Example 22 GiB requires six parts; exact count from actual size. Atomic publication / reject missing, truncated or mismatched parts. Retain loose backend for existing games; no silent fallback on invalid selected packed image. Host source remains available for shader extraction.

Add raw image backend at existing O2nIpcRomStorage {size, read} contract: boot validates header, table offsets and logical size, opens a bounded number of parts, publishes only after complete validation. Read callback uses existing raw IFile Read and part mapping, split requests at boundaries, loop on partial reads, reject out-of-range and zero progress; preserve game-thread TLS/IPC restrictions. No seek-shared mutable pointer, allocation or filesystem scan during normal guest reads. Keep current storage read-only. Preserve romfs_hide and movies.pack semantics by generating appropriate private image on host (apply validated overlays with original hash/size checks or explicitly reject unsupported combinations until implemented). Invalidate image when inputs/options change. No silent skipping. Aggregate diagnostics for reads, bytes, latency, failures; per-file diagnostics optional and not required for packed mode. Guest still may cache metadata and assets; runtime overhead does not equal total game memory. Target backend resident overhead <2 MiB excluding guest buffers and driver, test before claiming. No 80 MiB heap increase.

## Acceptance

- 210k/250k/500k synthetic inventories incl empty dirs, Unicode, long names, duplicates, case collisions, invalid paths, zero-length files, overflow; standard table/hash traversal and byte equality to source, use independent reference reader.
- Logical size >4 GiB, multipart boundaries, header/metadata reads, concurrent reads, short/failed reads, missing/reordered/truncated parts, out-of-range and malformed header/manifest, failure cleanup; no success on partial input.
- Validate host builder, actual 1.8.0 source inventory and sampled/full integrity checks before hardware. Measure PC generation time, copy time, Switch boot time, runtime heap, guest metadata allocations, SD latency p95 and p99, file handles. Preserve behavior of loose-mode profiles.
- Make check-public; no assets, keys, packed images or raw logs in git. Only after actual Switch mount/read success mark P01 closed for MKW. P02 requires real memory telemetry. Neither closed yet.

No production changes or hardware checks in this research. Next proposed action: implement the optional standard raw image host preparation and IStorage reader after user approves proceeding.
