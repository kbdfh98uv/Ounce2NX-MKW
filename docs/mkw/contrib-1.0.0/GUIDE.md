# Mario Kart World on Switch 1 with Ounce2NX: notes and code from a 1.0.0 port

This is a write-up of about 120 console test runs of Mario Kart World on a
stock-clocked Switch 1 (Atmosphère), using Ounce2NX v0.1.3. It comes with the
code changes and the tools that built the data packs. No game files, keys,
shader packs or other data from the game are included: everything here works
from your own dump.

## Where it is

- **Game version:** 1.0.0, base game (title `01000B445657C000`, main build ID
  `9e244438c3d8ef1c`). The runtime changes don't depend on the version. The
  game patches in `games/mariokartworld/patches/` are for 1.0.0 only (see
  "Moving to 1.8.0").
- **What works:**
  - The game boots and runs through every menu: title, character, kart and
    cup select.
  - The 3D scenes behind the menus draw: characters, karts, course previews
    and the world map.
  - Menus run at about 12 to 20 fps.
  - No GPU faults since test 116.
- **What doesn't work yet:**
  - **No race yet.** The race loads in the background during cup select, and
    memory runs out partway through: the game's own loader memory reaches
    about 1 GB, with the whole 3.2 GB used.
  - **The title screen's 3D scene is black.** The game never draws into its
    3D picture during the title. The command recorder drops some of the
    game's command records at exactly those frames (see "Open problems").
- **For comparison:** the course itself is small (its files are about 67 MB).
  What fills memory is the open world around it, plus the preloaded menus:
  the game loads all 369 menu layouts at the title screen and keeps them.

## What's in this folder

| Path | What it is |
| --- | --- |
| `ounce2nx-mkw-1.0.0.patch` | Every change to Ounce2NX, as one `git apply` patch on upstream `traumzip/Ounce2NX` commit `77a4656` (v0.1.3): runtime, host tools, tests and the MKW profile. 68 files. |
| `tools/` | Python scripts that build the RomFS overlay pack (`O2NRPAT2`): texture cuts, menu re-encoding, size-table and file-table fixes, load distances. |
| `GUIDE.md` | This file. |

The patch is against upstream 0.1.3. Your fork is far ahead of that, so it
won't apply to your tree as-is: take the parts you want. Each change in the
code has a comment saying what it fixes and which test showed it.

## Reproducing it

You need your own Mario Kart World dump (`exefs` and `romfs`), a Switch 1 on
Atmosphère, and Ounce2NX's usual setup (`docs/usage.md`).

### 1. Runtime and profile

```bash
git clone https://github.com/traumzip/Ounce2NX && cd Ounce2NX
git checkout 77a4656
git apply /path/to/ounce2nx-mkw-1.0.0.patch
```

Build the game runtime the usual way (we built in the
`devkitpro/devkita64` Docker image):

```bash
make -C app FRONT=game -j16     # gives build/o2n-game.nso
```

The profile is `games/mariokartworld/`. Its settings:

| Setting | Value | Why |
| --- | --- | --- |
| `memory` | `lazy` | the game's heap is only backed where it's touched |
| `lazy_heap_mib` | `9728` | 7680 crashed at boot |
| `game_cores` | `6` | the game's job pools need it; see below and `patches/cores.ini` |
| `texture_size` | `256` | |
| `phys_fold_mib` | `256` | terrain tile pools share memory past 256 MiB |

Settings we tested with in `game.ini`:
- `render = 1280x720`, with dynamic resolution, `dynamic_floor = 640x360` and
  `fps_limit = 30`;
- `skip_effects = both`, which leaves out shadow-map and reflection-map draws.

Copy the RomFS as a packed image: the game has about 206,000 files, more than
the runtime serves from a folder. Use `tools/host/o2n_romfspack.py` from the
patch.

### 2. Shaders

The patch includes two fixes to uam, the shader compiler, in
`tools/shaders/uam/o2n-uam.patch` and `changes.json`. Both come from
P4rfa1t/Ounce2NX:
- a missing shader epilogue after an early return, which leaves outputs
  unwritten;
- integer multiplies by negative constants near powers of two, which gave
  wrong results.

To use them, uam has to be rebuilt. It needs meson, ninja, bison, flex, g++
and python3-mako; we built it in an `ubuntu:24.04` container. Then rebuild
the pack:

```bash
scripts/build-shader-tools.sh --uam-only
python3 -I tools/shaders/o2n_shbuild.py --profile games/mariokartworld \
    --pack <out>/shaders.pack <extract dir> <work dir>
```

The patch also adds task and mesh shader building
(`tools/shaders/o2n_mesh*.py`, see `docs/mesh-shaders.md`): 7 task and 18
mesh shaders in MKW. Our build gave 11,538 shaders with 3 failures: two
"Invalid storage kind GlobalMemory" translations and one uam error.

### 3. The data pack (memory)

The runtime reads an `O2NRPAT2` overlay pack, `textures.pack` in the game's
folder. It replaces byte ranges of RomFS files. The format is a header, then
entries of `{u64 image offset, u32 length, u32 skip, u64 data offset}`.
`skip` is the number of bytes after the range that are never read; the
runtime doesn't read them either.

Set two environment variables, then run the tools in order from one folder.
Each step writes a `.pkl` list that `mkpack.py` reads at the end.

```bash
export MKW_ROMFS=/path/to/dump/romfs     # the dump's romfs folder (read only)
export MKW_OUT=/path/to/out               # cut files and the pack go here
pip install zstandard numpy pillow texture2ddecoder

python3 tools/romtab.py /path/to/o2n-romfs.img   # or its .o2n-parts folder
python3 tools/shrink256.py 256       # all Tex/*.bntx.zs cut to 256 px
python3 tools/shrinklay.py           # menu images re-encoded at half size
python3 tools/shrink64.py 64         # optional: world tile textures to 64 px
python3 tools/ldpatch.py 0.5 1.0     # optional: load distances x0.5
python3 tools/mkpack.py              # writes $MKW_OUT/textures.pack
```

1. **`romtab.py`** reads the RomFS file and directory tables from the packed
   image. It writes `files.pkl` (`{path: (image offset, size)}`) and
   `romtab.pkl`.
2. **`shrink256.py N`** cuts every `Tex/*.bntx.zs` texture to at most N
   pixels by dropping top mip levels.
   - Switch 2 BNTX is Maxwell block-linear, but swaps the 32-byte chunks at
     +32 and +64 of every 128 bytes. The runtime's `raw_swap` undoes that.
   - BRTI offsets: format +0x1c, width and height +0x24/+0x28, array size
     +0x30, layout +0x34 (low nibble is log2 of the block height), image size
     +0x50, alignment +0x54, mip pointer table +0x70.
   - Array textures are stored layer by layer, so they can't be cut by level.
     They're skipped.
3. **`shrinklay.py`** handles the menus. `Layout/*.blarc.zs` SARCs embed
   BNTX files. Single-mip BC4, BC5 and ASTC4x4 textures of 256 px or more
   are re-encoded at half size (`recode.py`; ASTC becomes BC3 and keeps the
   sRGB or UNORM suffix). The SARC is then rebuilt with the same alignment.
   This saved about 130 MiB of menu memory, which matters because the game
   keeps every menu loaded.
4. **`shrink64.py N`** applies the same cut, with a lower limit, to world-tile
   textures (`Piece_*`, `Shadow_Game*`, `RBake_Scene_World*`): 7.8 GB of
   source down to about 60 MB.
5. **`ldpatch.py RATE RATIO`** edits the BYML v7 settings in
   `System/GymlArchive/general_format` and `actorinfo_general_format`. It
   multiplies every `LoadDist` and `FarModelLoadDist` value of 1000 or more
   by RATE: 3,037 values in total, most of them 3000. RATIO sets the
   `LodInfo2GParam` `Ratio` of the Gridify and Stage_Middle/Far sets; 1.0
   leaves it as it is.
   - **Warning:** a ratio of 20 made the world pieces fall back to their
     empty dummy levels, and the game later stopped at the 96-thread limit.
     Leave it at 1.0.
6. **`mkpack.py`** builds the pack. Every cut file is recompressed and padded
   to its original slot, and three things are patched:
   - **The size table** (`ResourceSizeTable...rsizetable.zs`): the game sizes
     its load buffers from it. The value is `round_up(decompressed, 128) +
     8192`, which we checked exactly on 300 files. It has to be recompressed
     small enough to fit its slot: zstd btultra2, window_log 21, chain_log
     22, hash_log 22, search_log 8, min_match 5, target_length 999.
   - **The RomFS file table:** the game parses the RomFS itself through raw
     storage (fsp-srv 200). Unless each cut file's size is lowered in the
     table, the game reads, and buffers, the original size. This was worth a
     lot.
   - **Earlier pack entries:** an optional `old_textures.pack`, for example
     Ounce2NX's own texture_size pack, is kept, and its size table is used as
     the starting point.

Our latest pack was 474 MB, with 41,898 entries.

## Runtime changes worth knowing

All of these are in the patch, in `src/runtime/` and `src/common/`.

- **GPU stability:**
  - `walk_ok` (nvn_dk.c) checks command list memory region by region, so a
    piece that spans two readable mappings isn't refused ("list broken" in
    run 114).
  - `MultiDraw*IndirectCount` reads each draw's arguments after the CPU wait
    and leaves out draws with impossible values. Garbage counts were faulting
    the GPU on every new channel (runs 114 and 115). There have been no
    faults since.
  - GPU error handler patch (`patches/40-gpu-error.ini`): the SDK handler
    aborted the game on am's GPU error event, so it now clears the event and
    the runtime logs it.
- **Threads and cores:**
  - `patches/20-worker-wake.ini` and `30-pool-sync.ini` fix a lost-wakeup
    race in the game's job workers. With six cores' worth of threads folded
    onto three, a worker could sleep through its stop for good (runs 7 to
    11).
  - `patches/cores.ini` makes the job-pool maker start workers for 3 cores,
    while the game is still told 6 elsewhere. Without it the game hits the
    96-thread limit (`CreateThread` returns `0x10801`, then `svcBreak 0x1a03`
    at `sdk+0x17b124`). Setting the global core count to 3 broke boot.
- **RomFS:** the overlay pack reader (`romfs_io.c` `p2_read`) honours each
  entry's `skip`, and `romfs_boot.c` checks entries are in order.
- **Memory:** the lazy heap is 9.5 GiB. The game's NVN pools are lazy and only
  their touched parts are mapped (about 1 GB mapped of 3.5 GB of pools).
  There's also a zero-chunk reclaim.
- **Command recorder (newest):** `nvnCommandBufferFinalize` now logs why
  records were dropped, as a reason bitmask (outside begin/end, too large,
  too little command memory from the game's callback, no control memory) and
  the first dropped op.
- **Diagnostics:**
  - an on-screen status strip with frame, memory and GPU state;
  - a RomFS read trace (`logs/reads.bin`, 16-byte entries `{u64 offset, u32
    size, u32 ms}`);
  - the game's loader-memory lines in `last.log`.

## Open problems and leads

1. **Memory for the race.**
   - The game's loader memory (MapPhysicalMemory, the job chain from
     `main+0x457790`) holds every loaded file. It's about 700 to 770 MB in
     the menus after the menu cut, and over 1 GB while the race loads.
   - Pools come to about 1.1 GB, the game heap about 850 MB and the runtime
     about 280 MB.
   - Not tried yet:
     - shrinking the world tile window (Piece_Gridify is 16x16 tiles with a
       6x6 window loaded; Shadow tiles are 128x128 with a 10x10 window). The
       requester is at `main+0x766914`, called through the pointer at data
       `0x31ca7f0`;
     - fewer racers;
     - freeing menu layouts before the race.
2. **The black title scene.** The command recorder drops 3 to 14 records per
   command buffer, and only during the title. The reason report above will
   say why. The real NVN asks the memory callback for more and aborts rather
   than drop, as your `nvn-recording-failure.md` also found.
3. **Slow loading.** One title frame spent 2.3 s in RomFS reads. On the
   Switch 1 the CPU decompresses zstd; the Switch 2 has a hardware
   decompressor.

## Moving to 1.8.0

- The runtime, uam and pack tools don't depend on the version: run the tools
  on a 1.8.0 dump.
- `games/mariokartworld/patches/*.ini` use 1.0.0 addresses. Each patch's
  comment describes the code it changes, so it can be found again in 1.8.0.
- Our render-size words came from mkw-recomp's `patches-mkw.txt`, which
  matches 1.0.0.
- The sizes in the file table and the size table come from your own dump, so
  they are correct for any version.

## Credits

Built on traumzip/Ounce2NX v0.1.3. The uam fixes are from P4rfa1t/Ounce2NX.
Some of the tile, memory and threading leads came from reading
kbdfh98uv/Ounce2NX-MKW's notes.
