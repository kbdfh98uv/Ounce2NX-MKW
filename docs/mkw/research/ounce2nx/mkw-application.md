# Apply findings to MKW 1.8.0

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../../final-status.md).

No numbered phases. Earliest concrete blockers first, independent investigations in parallel only when useful. Target remains a complete race before 2026-12-14 Uruguay time; not guaranteed.

| Finding | Evidence | Next action |
| --- | --- | --- |
| Full RomFS fails walker cap | Static confirmed, 32768 versus >206k reference files | Refactor bounded RomFS metadata and test synthetic large tree before full boot; measure peak memory. |
| Mesh/task stages not supported | Static confirmed extractor omission and no-op NVN entry points | Identify actual 1.8.0 stages/calls; bounded compute/conventional-draw path if essential. |
| Heap request exceeds physical RAM | Reference 1.8.0 heap, current lazy mechanism | Use verified profile; measure reserve, committed, scratch and shared aliases, no fake memory success. |
| Terrain virtual textures | Reference nxnative and mkw-recomp | Validate existing nvn_vpool selftest, page mappings, mip tails, storage kind and coherence. |
| SDK21 and newer ARM instructions | Reference SDK and existing classifier | Audit actual imports, instruction census; implement missing semantics with tests. |
| 30 FPS without slow-motion | Game's own mode from references, tennis gate precedent | Preserve game timing; prefer native 30 FPS mode, compare race timer to wall time. |
| Real render-size reductions | Three existing profiles and reference patches | Apply verified MKW allocation+render+projection changes, keep UI, reduce shadows/effects with measured benefit. |
| Shader quality and build time | Existing incremental tools | Compare census, stage pairs and failure logs; only rebuild changed code; local 1.8.0 pack. |

## Diagnostics workflow already present

config/settings.ini.example: log_level, svc_trace, ipc_trace, boot_stop=selftest/map/run, retry_stop, overlay, diagnostics. Logs off by default; use info and focused traces initially, avoid timing under heavy captures. stall.c snapshots paused thread registers/frame chains and resumes before logging; first stall 15 s, subsequent 60 s, maximum four reports; presentation samples at 60 and 150 s unless profile override. boot reports build ID and memory, module rewrite counts; crash handler and game logs locate module+offset. gfx and NVN selftests exercise mapping, compute and graphics. nvn_dk.c provides GPU/pass/draw reports, shader load/missing logs, image formats, frame pacing, memory census and shader prefetch stats. Diagnostics can stall seconds; disable for benchmarks. SaltyNX/NX-FPS integration exposes presented rate/resolution. Fetch logs locally with the existing transfer tool; don't commit raw logs or shader packs.

## Implementation rules

Reuse already existing runtime and tools first; reference sources can fix specific gaps. Keep game profile build-locked; distinguish verified old words from guessed offsets. Commit source/test changes together, keep game-neutral runtime and MIT-compatible attribution. Avoid unrelated release/appimage work while boot is blocked. Test portable common components on host with synthetic input; make check-public, check-cave when assembly changes, app build when toolchain available. Release workflow is manual/tag-triggered, not a push CI check. Hardware-only checks remain pending. Track exact runtime build ID, dump ID, settings, actual game speed, peak memory, frame time and correctness; report missing evidence explicitly.

Current blocker: local dump not verified; large RomFS capacity is independently actionable now with synthetic inputs. No production code or tests changed or run in the research commit.

## RomFS architecture decision proposal

See [RomFS alternatives and host measurements](romfs-alternatives.md). Preferred: offline standard raw RomFS image, bounded split reader using existing IStorage contract, retain loose backend. Research only; no runtime changes. P01/P02 remain open.
