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

## Nonempty geometry fixture (v0.1.2)

The original direct tuple with a count in logical UBO 0 and 24-byte rectangle records in SSBO 0 has been inspected privately against the translated original GLSL and pack binding manifest. The fixture supplies synthetic rectangle bounds and a flat red attribute, not game assets. It does not alter the original DKSH modules. For 1, 2 and 32 rectangles, under each policy, the independent CPU oracle requires exactly 4 vertices, 2 triangles and 6 source/corner indices per rectangle, exact position and primitive attribute words, mesh count, draw args and a 64x64 red-channel raster mask (1024, 512, 1536 nonzero pixels respectively). Undefined G/B/A outputs are deliberately ignored. Both policies must separately match the oracle. The previous 88 zero-input checks still run. Any mismatch fails closed, with precise log location and expected/actual values. This proves only the reviewed tuple under these inputs, not real game resource ABI or the other 21 nonempty paths. No gameplay claim. 

A second reviewed direct tuple negates X and reverses the triangle index order. Its fixture pre-reflects the X input so the same independent raster/position oracle applies, but verifies the distinct raw index sequence. Both variants must pass all three cases under each policy (12 nonempty checks). The other four direct and sixteen paired tuples remain smoke-only.

## Physical v0.1.2 result and v0.1.3 verifier correction

Owner's physical Switch V1 run completed both conservative-policy smoke rounds (44 executions), and passed the first original direct tuple's nonempty 1-rectangle and 2-rectangle cases, including vertex/primitive/index checks and the red-channel image oracle (1024 and 512 pixels). The 32-rectangle case reported index count 192 and mesh count 64, but the verifier incorrectly applied the 128-source-vertex bound to the primitive-mode draw index 128. The production scatter shader explicitly emits source-corner IDs in primitive mode; those IDs may reach 191, while raw source indices must still be below 128. v0.1.3 uses a live-group corner bound for primitive mode and a live-group vertex bound otherwise, retains the exact fixture raw/draw-index and raster checks, and separates count failures from structural failures. CPU regression covers the physical boundary, both modes and invalid live/capacity. The remaining cases and second policy have not yet passed on hardware. No runtime shader or pack change; re-run using the same private packs.

## Physical v0.1.3 and extended direct fixtures

Stock Maxwell log: 88/88 zero-input executions and all 12 nonempty rectangle cases passed, both policies, including 128 vertices / 64 primitives / 192 indices / 1,536 red pixels per full group. Mean geometry ticks 73,269 vs 70,619 (3.62% reduction in this small diagnostic, not gameplay performance). v0.1.4 adds four direct tuples with separately allocated constant banks, square and circle inputs, exact position/index/primitive checks and UV comparison. Disk alpha, zero-texture alpha and wire blue have selected-channel value oracles; spiral alpha has coverage-only checking, not exact effect fidelity. The four new tuples require another physical test; no paired nonempty certification yet. Existing packs unchanged.
