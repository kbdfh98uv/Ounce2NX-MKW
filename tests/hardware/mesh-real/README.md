# mesh-real: real-shader certification harness

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../../../docs/mkw/final-status.md).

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

## Physical v0.1.4 failure and v0.1.5 differential evidence collection

The owner's stock Switch log passed both conservative zero-input rounds (44 executions) and six previously reviewed rectangle cases, then stopped at program 0 / GEO_DISK / one square: count and vertex/UV checks passed, but primitive 0 was 0x00000000 instead of the proposed 0x40000000. No exact index or pixel oracle was reached for this fixture. Root cause remains unresolved; the input ABI and expected value require independent verification against the private original instructions and translated body. This is not evidence of a general runtime failure or of an incorrect oracle alone.

v0.1.5 preserves all existing expected values, packs and production paths. Once a fixture's fence retires and structural/count checks pass, it accumulates vertex, primitive, index and selected-channel pixel discrepancies, logs up to four examples per category and exact mismatch counts, records synthetic input words and continues to the other fixtures and both policies. Structural/count, driver, bounds or retirement failures remain fatal. A semantic failure remains a failing case, never a certification pass. The final summary requires 88 successful zero-input executions, 36 successful nonempty cases, zero semantic failures and cross-policy image equality; incomplete execution cannot pass. Existing pack files can be reused. This revision is an evidence-collection improvement, not a root-cause fix or a hardware result. Do not enable runtime activation on its basis.

## Physical v0.1.5 — complete execution, 106/124

Owner's log completed 124 cases, 88/88 zero-input, 18/36 nonempty, 18 semantic failures; zero-input image equality across both policies passed. All 36 nonempty cases passed exact count and index checks. Both policies produced the same mismatch counts for each fixture. Rectangle, mirrored rectangle and textured square passed 6/6 each. Disk and spiral exported zero instead of the proposed 0x40000000 for all 2/4/64 primitives; disk alpha was zero everywhere (812/416/384 mismatched pixels), spiral coverage matched (812/416/384 pixels, exact intensity not checked). Wire position, indices and coverage were correct; the right-hand vertices exported U=1 instead of the oracle's U=0 (2/4/64 mismatches); blue value mismatches were 116/56/0 for 1/2/32 squares. These observations narrow the investigation to the fixture/semantic attribute path and selected-channel oracle; they do not prove the original shader's intended values. No production changes or new pack required for this run. Arena peak 9,568,256 bytes, CPU metadata 55,508 bytes for both policies. Physical certification of the remaining three direct tuples is pending independent private-source review. No runtime activation or gameplay claim.

## Private direct-shader root cause probe

From the private checkout root (no game-derived artifacts should enter Git):

```sh
python tools/host/o2n_mesh_direct_probe.py private/mkw-mesh-capture private/mkw-mesh-translation --out private/direct-probe.json
```

The static report rechecks six exact direct tuples, capture/translation identities, generated wrapper and binding plans. It contains original-derived mesh/pixel bodies and instruction words. Keep it private. On Linux with EGL/OpenGL and the existing host test backend, add `--gl` and choose a fresh output filename. The optional compute probe compares untouched GLSL output with a separate shared-memory capture, reads full raw ISBE stage words, repeats the three fixture sizes, and changes circle record word 3 and selected UBO words independently. Failed experiments are recorded rather than treated as successful; no original code or packs are changed. This is compute-only differential evidence, not original Ampere execution or raster certification. Unsupported GL features remain blockers. Synthetic regression tests cover fixture words, bounded instrumentation, binding format and a known shared/output comparison; CI and actual private tests must be checked separately.

Wire hypothesis: saturate the maximum of the U and V interior-distance ramps rather than the V ramp alone. This predicts all logged mismatch counts (116, 56, 0) and individual examples (239/80, 255/80, 255/159); it is not proof of the original fragment expression. The expected U=0 vs observed U=1 at right-hand vertices also remains pending source review. No certification oracle is weakened or changed by this tool. Disk and spiral require tracing the original flat attribute to distinguish input, translation and export errors. Do not rerun the same hardware diagnostic until private evidence yields a correction or a necessary discriminating experiment.

## v0.1.6 fixture correction from the owner's exact compiled packs

Private pack inspection verified the O2NMSPK1 index digest, all 36 module digests, and all 22 tuple references to the 16 external fragment entries. Mesh and pixel pack sizes are 216908 and 32248 bytes. No game-derived code or pack has been committed. The Maxwell compute instruction streams for disk and spiral are identical except for one constant-buffer count operand (at code offset 0x1f8); their logical storage slots differ as expected. Using the public envytools GM107 instruction definitions (envydis/gm107.c), the fourth record word is loaded from byte offset 16*i+12 into R5 and exported unchanged by the two shared primitive stores. The old fixture zeroed this input yet required 2.0 in the output. v0.1.6 initializes the fourth word to the independently specified 2.0; the flat-attribute check remains exact. The disk fragment uses the flat varying for interior alpha, consistent with the v0.1.5 zero-alpha image. Spiral retains its coverage-only oracle. The wire fragment computes both UV ramps (2*u-1 and 2*v-1, absolute value, 1 minus absolute, max, then saturated multiply by 10). The previous Y-only oracle predicted exactly the 116/56/0 observed errors at the three square sizes; the corrected oracle uses both axes and requires U=1 at right-hand vertices. Host regression checks the observed individual pixel values, mismatch totals and circle input words. No production shader, wrapper, runtime, memory arena or synchronization change; the exact existing packs are reused. This is compiled Maxwell evidence plus physical v0.1.5 observations, not a reconstruction of the original Ampere source. v0.1.6 requires a fresh physical run; 124/124 is not claimed until the log passes. The earlier private probe remains a v0.1.5 baseline (zero fourth word, plus independent perturbations) for source-level differential review.

## Physical v0.1.6 — direct geometry fixture milestone certified

Owner-reported stock Switch V1 run completed 124/124: 88/88 zero-input executions and 36/36 nonempty direct fixtures (all six tuples, 1/2/32 quads, both synchronization policies), zero failures, all per-case vertex/primitive/index/selected-channel oracle mismatch counters zero, and zero-input image equality PASS. Both setups verified 36/36 module digests and 16 fragment entries for 22 programs. Disk, Spiral and Wire all passed 6/6 after the fixture-only corrections. Spiral remains coverage-only, textured uses a zero texture, and this is not full original-game visual fidelity. Arena peak 9,568,256 bytes (9.125 MiB), CPU metadata 55,508 bytes under both policies. Mean nonempty GPU ticks 78,817.78 conservative vs 76,860.44 candidate (~2.48% lower in this run, not gameplay FPS). Raw log stays private; SHA-256 eb5eed3915e11e0d9acb2bbef65487194abb4235c77a21c886434cf487854ad3. The v0.1.6 build at b619bad879706c29f1dd42cf3656cb1fff7e8ee2 passed all jobs in Actions run 48547216199. Direct fixture certification is closed at this scope; next gate is nonempty original Task+Mesh fixtures for the 16 paired tuples, then resource ABI, bounded batching and mixed replay. Runtime activation remains disabled by default; no game boot or gameplay claim.
