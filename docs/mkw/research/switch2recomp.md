# Switch2RECOMP — reference study

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../final-status.md).

Root `LICENSE.txt` is GNU AGPL v3, additional `NOTICE.txt` preserves startup screen and attribution for covered derivatives. Eden backend includes GPL-3.0-or-later code. Some bundled components use MIT/Apache and other licenses. Keep this snapshot a behavioral reference, not a code donor to the MIT fork absent explicit licensing review.

## Relevant code map

- `a64.py`, `codegen.py`, `nxloader.py`, `switchrecomp.py`: static ARM64 decode, lift, module load and generation. Ounce2NX's Cortex-A57 rewrite is smaller and preferable to complete recompile. Use architecture specifications and independently authored tests for unsupported instructions.
- `tests/a64/gen.py`, `tests/a64/main_ref.c`, `tests/a64/run.sh`, `tests/a64/fp16.py`: differential test approach using known reference behavior. No test results were run in this study.
- `runtime/mem.c`, `ipc.c`, `svc_core.c`, `svc_fs.c`, `svc_hid.c`, `svc_ns2.c`, `svc_vi.c`: reference for memory and service semantics; desktop host assumptions not applicable directly.
- `runtime/sm86.c`, `shader.c`, `shader_proc.c`, `gpu_gl.c`: Ampere instructions, task/mesh expansion, shader jobs, and OpenGL lowering. `tests/sm86_mem/`, `tests/sm86_predicate/`, `tests/sm86_color/`, `tests/sm86_gbuf/`, `tests/sm86_length/`, `tests/sm86_mul/` suggest test categories.
- `runtime/nvn/` Vulkan renderer and `tools/nxshader/` derive in part from nxnative and other sources; fetch the original permissively licensed implementations for any direct reuse. No live translator needed on Switch V1 when Ounce2NX already builds offline.

## Useful diagnostics from DEVELOPER_GUIDE.md

Track the last unfinished GPU pass, shader, wait fence and thread state; compare exact draw inputs across runs. Correct resource aliases (render targets and textures may name the same guest addresses), mip/layer selection, zero tails on short constant buffers, and loop-control correctness. Treat a shader loop guard hit as an error to diagnose, not a performance fix. The guide's F5 trace/replay workflow is a model for compact independent fixtures, not code to import. Desktop GL driver workarounds and Eden renderer are out of scope.

NOTICE also attributes parts of task/mesh behavior to Eden and instruction fields to Mesa NAK. Respect their original licenses. No AGPL/GPL code has been copied.
