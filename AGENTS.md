# Ounce2NX-MKW repository contract — historical project

**Project discontinued on 2026-12-27.** The owner has ended development. Read [the final status](docs/mkw/final-status.md) before changing anything. The former development contract below is preserved only as historical context; its deadline, work loop, tasks and implementation priorities are no longer active.

## Current archival policy

- Do not resume feature work, experimental porting, release generation, or autonomous work on former backlog items without an explicit new owner request.
- Preserve the source, existing branches, attribution, licensing and evidence. Do not merge experimental branches or force-push as part of documentation maintenance.
- Distinguish recorded hardware observations, host tests, cross-builds and unverified claims. Do not present this fork as playable.
- Keep proprietary game files, keys, raw dumps, generated packages, private logs and local paths outside the public repository. Verify public-tree hygiene before publishing.
- Documentation corrections should be focused, accurately sourced, and must not imply ongoing maintenance.

---

## Historical development contract (superseded)

Scope: this repository, on main. Target Mario Kart World 1.8.0 and Switch V1 with 4 GB physical RAM. Deadline target: 2026-12-13 23:59 America/Montevideo. The user wants continuous implementation driven by the current blocker, not numbered phases or artificial progress percentages.

## Work loop

1. Read current HEAD, docs/mkw/README.md and relevant code. Reproduce or inspect the earliest concrete failure.
2. Implement the smallest correct fix; keep game-specific facts in games/mario-kart-world/ and generic fixes in the existing runtime or tools.
3. Run appropriate local checks and record exactly what passed, failed or could not run. Commit coherent changes to main; never force push.
4. Use real hardware logs when available. Update the current blocker and next actionable experiment. Do not claim gameplay on the basis of successful compilation.

## Reference research

Before implementing a subsystem, consult docs/mkw/research/README.md and integration.md. Use the MIT source files selectively when compatible, retain notices and record provenance; treat AGPL/GPL Switch2RECOMP as behavioral reference only unless licensing is explicitly reconsidered. Do not reimplement already available compatible functionality without checking it first.

## Technical rules

- Preserve the existing upstream directory layout and reference games; avoid unrelated refactors and duplicate graphics backends.
- Respect GAME_THREAD_OBJS restrictions in app/Makefile and the rules in src/runtime/README.md; use typed errors and bounded diagnostic logs for unsupported operations.
- Keep guest memory, committed memory, GPU pools and staging budgets separate. Never blindly clamp a heap or return fake success for an unsupported service.
- A patch needs the exact 1.8.0 module build ID, offset convention, expected old word, new word, reason, provenance and test evidence. No offsets transplanted across builds without verification. Use asm/ and the existing cave generator when needed.
- Prioritize boot blockers, essential NVN/shader functionality and memory correctness; use smaller render targets and texture settings only after verifying their semantics.
- Use native execution; no JIT or complete guest CPU emulation.
- Do not copy third-party implementation without reviewing the actual license and attribution obligations; prefer independently implemented interfaces and verified behavior. Record reference commit and relevant source path.

## Private inputs and validation

OpenCode/Ghidra may operate on the user's local dump. Do not commit the dump, extracted code, keys, raw decompilation, shader packs, logs, local paths or generated titles. Keep these outside the checkout or under ignored private/. Share only minimal sanitized findings needed for implementation.

Run make check-public before publishing. Run make check-cave when modifying cave assembly (requires devkitA64). Build app and shader tools when relevant. Existing release CI runs on tags or manually, not on ordinary pushes. Keep release artifacts free of proprietary content. Test actual race behavior on hardware before reporting it as supported.

## Upstream findings to use during implementation

Read docs/mkw/research/ounce2nx/README.md and subsystem notes before changing runtime. Confirmed large RomFS blocker can be fixed/tested with synthetic data without waiting for local dump. Do not merely increase the entry cap or skip assets. Mesh/task are not implemented in current runtime; do not report them as supported. Follow upstream per-game optimization evidence and preserve required synchronization, data lifetime and simulation speed.

## Shader research findings

Read docs/mkw/research/shaders/README.md and linked notes. Prioritize confirmed BAHS extraction gap; preserve shader key ABI and existing offline Ryujinx/uam pipeline. Do not assume 48 KiB shared memory fails on Maxwell just because it fails on Apple GPUs. Do not change emitters, shared memory sizes or optional mesh passes without concrete evidence and tests. ounce-devkit targets Switch2; retain Switch1 devkitA64/libnx/deko3d/uam.
