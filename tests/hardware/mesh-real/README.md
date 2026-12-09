# mesh-real: real-shader certification harness

Standalone Switch V1 homebrew that certifies the **isolated** Mario Kart World
1.8.0 task/mesh/pixel subset on physical hardware: 22 program tuples (6 direct,
16 task+mesh), 36 deduplicated modules and 16 conventional fragment entries
(`docs/mkw/research/shaders/mesh-real-pack.md`). It is not a game hook, it
modifies no game file, and it ships no proprietary bytes: the two packs are
private inputs read from `sd:/switch/mesh-real-cert/`.

## What it checks on the GPU

1. Pack identity against the exact main NSO build ID, SHA-256 of all 36
   modules and of every fragment entry used (`o2n_mp_load`,
   `o2n_mp_pixel_matches`, `o2n_me_pixel`).
2. Ordering and counts: 22 programs, the 6 direct tuples first, 16 distinct
   fragment keys, all matching `mesh_real_expect.h` (numbers already public in
   the research notes).
3. Per program, with zeroed inputs (geometry arena, dummy uniform/storage
   banks, sampled texture, support buffer): one bounded batch through
   `o2n_mng_batch`, then readback of the generated draw arguments, the compact
   index buffer and the rendered64x64 target.
   Structural invariants: finalizer error 0, `instanceCount=1`,
   `firstIndex/vertexOffset/firstInstance=0`, `indexCount` divisible by the
   topology and within `live * primitives * topology`, draw indices below the
   vertex capacity, compact dispatch header consistent for paired tuples,
   `live=1` for direct tuples, monotonic GPU timestamps.
4. Determinism and policy equality: every round is repeated and both sync
   policies (`o2n_mng_sync_candidate` off/on) must produce byte-identical
   images for every program.

Everything is logged to `sd:/switch/mesh-real-cert/mesh-real-cert.log`.

## What it does not claim

No gameplay, no visual fidelity, no performance. Compilation or a clean local
build certifies nothing; only the on-device log from a physical Switch V1
does, and only for the structural/equality checks above. The subset is not a
replacement for the game's full conventional pack.

## Build and run

```sh
O2N_REAL_PACK_DIR=private/mkw-mesh-pack-real ./tests/hardware/mesh-real/build.sh
# copy build/mesh-real-cert/switch/mesh-real-cert to sd:/switch/mesh-real-cert
```

Launch `mesh-real-cert.nro` from the homebrew menu on a stock Switch V1,
press Plus to exit, then retrieve `mesh-real-cert.log`. Expected output on
success: `PASS policy=0 ...`, `PASS policy=1 ...`, `PASS image equality ...`
and finally `PASS both policies; preserve this log`.

## First physical run and readback fix

Owner's first real-pack run on Switch V1 reached `module digests 36/36`, `fragment entries 16 for 22 programs` and `setup ok policy=0 programs=22`, then exited before any round result. The Deko3D counter ABI requires a 16-byte-aligned 16-byte report (counter followed by timestamp). The former offsets 64/72 overlap and the latter is misaligned; it also overlaps the old index window. The diagnostic now uses 64/80 and index offset 96, reads timestamps from report+8, statically checks alignment and non-overlap, and logs recording/submit/fence checkpoints. This is a confirmed diagnostic bug, not yet proof of the exact crash cause. Re-run on hardware with the same private packs. CI builds the standalone NRO without any proprietary data.
