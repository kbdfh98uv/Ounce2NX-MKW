# Ounce2NX-MKW — final project status

**Discontinued on 27 December 2026.** The maintainer has ended development because other ports have progressed further. This repository is preserved for historical reference, not as a playable game release or a supported product. No further development, fixes, releases or support are planned.

## What was actually demonstrated

| Milestone | Evidence and boundary |
| --- | --- |
| Initial physical guest execution | [10 December first boot](first-boot-2026-12-10.md) documented initial execution on physical Switch V1. This did not establish playable gameplay. |
| First sampled game image | [Run twelve](research/boot-12.md), recorded in main on 21 December: 532 of 576 valid samples were non-black in the first game-texture probe; at least 256 presentations were recorded. The process exhausted its memory (3,284 of 3,285 MiB used). The log did not identify the scene. |
| Later memory runs | The [22 December report](https://github.com/kbdfh98uv/Ounce2NX-MKW/blob/e9734ec7ae29da9b727db8ec9f679a2b2402acfb/docs/mkw/research/memoria-2026-12-22.md) records five physical-console logs from the owner. The last execution recorded 272 presentations and finished with about 287 MiB of free process memory, but stopped with a graphics-driver memory failure. The owner reported seeing the loading screen; the logs do not establish a menu or race. |
| Desktop tooling and tests | Historical [Windows-native integration](https://github.com/kbdfh98uv/Ounce2NX-MKW/blob/e9734ec7ae29da9b727db8ec9f679a2b2402acfb/docs/mkw/windows-native-integration.md), host checks and cross-builds document tooling and implementation progress. These are not proof of console rendering correctness or game playability. |

The project's target was Mario Kart World 1.8.0 on Nintendo Switch V1 (4 GB physical RAM). These statements summarize the existing reports, not a new independent verification of private game inputs or logs. No completed race, stable frame rate, 30 FPS benchmark, sustained playability or full graphics correctness was demonstrated by the recorded evidence.

## Final branch snapshots

The following are the relevant pre-closure source snapshots. Branches are preserved separately; this documentation update does **not** merge them or imply that their experiments were integrated into main.

| Branch | Last recorded commit before closure | Scope |
| --- | --- | --- |
| `main` | [`e3c4302e`](https://github.com/kbdfh98uv/Ounce2NX-MKW/commit/e3c4302e4948007ee300aa443877987e246a6c69) — 2026-12-21 | Latest main-branch run-twelve evidence. |
| `diag/mkw-gpu-backing` | [`9e5d0c06`](https://github.com/kbdfh98uv/Ounce2NX-MKW/commit/9e5d0c06b86b00cff4c1d04c168b65d2c48ed737) — 2026-12-22 | Separate diagnostic follow-up; not merged into main. |
| `windows-native-support` | [`e9734ec7`](https://github.com/kbdfh98uv/Ounce2NX-MKW/commit/e9734ec7ae29da9b727db8ec9f679a2b2402acfb) — 2026-12-23 UTC | Latest branch documentation of the 22 December memory tests and experimental memory changes. The final changes remained untested on physical hardware. |

The remaining branches and their history are retained as historical snapshots. No claim is made that they represent maintained or released alternatives.

## Unresolved at closure

- Process and graphics-driver memory exhaustion; no validated resolution for the final failures.
- Menu access, a complete race, sustained rendering and reliable gameplay.
- Full shader correctness, real Mesh/Task rendering and hardware validation of the remaining graphics/service gaps.
- Stable performance, compatibility across configurations and a supported release.

These are limitations of the final snapshot, **not a new roadmap**. The [former backlog](remaining-work.md) retains the original verification statuses; incomplete work has not been marked as complete.

## Documentation map

- [Historical development guide](README.md)
- [Fork change history](changelog.md)
- [Research index](research/README.md)
- [Physical run twelve](research/boot-12.md)
- [22 December memory report (branch-pinned)](https://github.com/kbdfh98uv/Ounce2NX-MKW/blob/e9734ec7ae29da9b727db8ec9f679a2b2402acfb/docs/mkw/research/memoria-2026-12-22.md)
- [Windows-native tooling report (branch-pinned)](https://github.com/kbdfh98uv/Ounce2NX-MKW/blob/e9734ec7ae29da9b727db8ec9f679a2b2402acfb/docs/mkw/windows-native-integration.md)
- [Historical profile documentation](../../games/mario-kart-world/README.md)
- [Maintenance policy](../../CONTRIBUTING.md)
- [Licensing and notices](../licences.md)

The existing source and documented research remain credited to their respective contributors. No Nintendo game data, private logs, keys, or proprietary assets are added by this closure. The project is unaffiliated with Nintendo. The original upstream project has its own status and is not being discontinued by this fork's maintainer.
