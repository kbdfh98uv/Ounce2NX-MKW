# Proposed implementation order (not numbered project phases)

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../../final-status.md).

The most immediate shader blocker confirmed by reproducible synthetic tests is missing BAHS extraction, not unimplemented UP2UR or a proven 48 KiB limit.

- Adapt nxnative MIT BAHS parser into Ounce2NX extractor, preserving runtime key ABI. Add bounded SARC/member recursion, explicit unsupported/error census and NDSR only as needed. Include synthetic tests for false descriptors inside controls, descriptor-like payload outside records, malformed/empty arrays, out-of-bounds code, reflection-only BAHS, nested compression, duplicate keys/variant metadata and stage mismatch. Regression tests for existing BNSH/GLSLC paths. Compare raw records and unique keys separately. Record source path/hash and license.
- On actual verified 1.8.0 dump, build all-stage census incl ts/ms even before support; compare to reference 11601 with normalized keys/stages, full controls, source path and duplicates; reconcile missing/extra rather than force count. Reference Mac counts not universal. No game data committed.
- Compile conventional stages through existing pipeline with .NET10/uam. Classify missing extraction, unsupported instruction, invalid control/reflection, GLSL failure, uam failure, scratch/binding issues, hardware execution errors. Differential tests with nxnative and mkw-recomp, fix only failures shown. Preserve precise and original resource semantics. Keep local shader build incremental; no global recompilation unless tool changes.
- Test native 48 KiB compute, high constant offsets, integer attachment output, LDS/STS stride, texture formats, barriers and register/spill budgets on Switch. Do not assume Mac workaround required.
- Identify essential mesh passes with first boot/race traces; use verified optional simplification or bounded compute fallback. Hardware acceptance at 30 FPS is separate from compatibility. Do not preemptively implement RT or HDR.
- Full cross-build of earlier Packed RomFS and memory changes remains pending. Initial runtime build + exact profile and first boot can proceed as soon as local dump and conventional shader pack are ready. Do not wait for perfect all-stage compatibility to start diagnostics.

## Evidence required

Host tests passing != DKSH compiled != GPU shader correct != game playable. Record counts separately: discovered records, unique keys, translated, DKSH compiled, retry approximations, unsupported stages, loaded, missing, failed dispatches and actual frame time. First complete race without OOM or rendering-breaking error, correct timer speed and result screen. Only claim verified what actually ran. No production code changed in this research.
