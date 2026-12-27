# First physical MKW guest execution — 2026-12-10

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](final-status.md).

**Result: PASS for initial guest execution; FAIL for continued game initialization; NOT TESTED for menu, race and FPS.**

## Provenance and reproduction

Owner-supplied local build/transfer transcripts and physical Switch V1 `last.log`, reviewed on 2026-12-10. Raw logs, local paths, keys, game assets and executable bytes are not published. Source baseline for the downloaded artifact: [481f5b5](https://github.com/kbdfh98uv/Ounce2NX-MKW/commit/481f5b5b1874a5998f8657fffd817784d5e6e0d0); [runtime workflow artifact](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/48559491607/artifacts/16411701903). The log reports Ounce2NX 0.1.3 runtime build `fbeee4161af059a6`, firmware 22.5.0. The artifact checksum check passed for NSO, NPDM, COMMIT and TOOLCHAIN; the COMMIT file contents were not separately shown in the transcript. The experiment used the application ID defined in [the MKW profile](../../games/mario-kart-world/profile.ini). System clock policy; observed CPU 1020 MHz, GPU 307 MHz, memory 1600 MHz (no runtime clock request; external clock configuration not independently verified). Loader-only profile; conventional shader pack absent and Mesh replay not activated.

Local setup used WSL2 Ubuntu, switch-tools, and pinned hacBrewPack. Deep preflight: 5 matching NSOs, 15 verified segments, numeric version 917504, mapped module bytes 85,917,696. NSP generated: 1,316,568 bytes. Packed RomFS: 206,202 files, 124 directories including root, 23,500,548,960 bytes, six parts. Host verification and every SD part SHA-256 check passed; manifest, ready marker, modules, settings and NSP copied successfully.

Follow the [profile reproduction instructions](../../games/mario-kart-world/README.md#first-real-boot-guarded-experimental-loader-probe). Retain private originals and image; runtime-only updates can reuse the verified SD image if profile and format remain compatible.

## Observed physical milestones

| Milestone | Result |
| --- | --- |
| Runtime instruction self-test | Passed, including rewritten PAC/LSE/RCpc/SVC/tick/PACGA test sites; not exhaustive instruction semantics |
| Original module load and map | Five modules mapped, 402,084 patch words used of 887,808; 63 graphics hooks installed |
| Packed RomFS | Six parts recognized; no loose walk; guest IStorage reads succeeded at header, high metadata offsets and file region |
| Mandatory lazy heap | Reserved 9,728 MiB virtual, 64 KiB chunks; fault/resume, commit/release, reclaim and own-memory tests passed |
| Runtime GPU self-tests | Passed record/replay, clear, sync/readback, sparse virtual pools, depth mapping and texture tests; not game rendering |
| Guest code | First SVC 0x06 QueryMemory at rtld+0x2170; subsequent original MAIN call stacks, service calls and guest threads observed |
| Guest graphics | Display/layer creation and NVN bootstrap/device initialization observed; one black layer frame, not rendered game content |
| Continued initialization | Data abort; guest main thread exited; report written |
| Gameplay | No usable game image, menu, race, FPS or full game memory-fit evidence |

The log reports 86 IPC calls, one failed, 67 distinct commands. Video decoder exports incomplete (21/27 found); absence of shaders.pack explicitly logged. Neither observation proves the cause of this crash.

## Memory samples

| Checkpoint | Used MiB | Free MiB |
| --- | ---: | ---: |
| Start / before load | 129 | 3155 |
| After map / heap setup | 217 | 3067 |
| Guest entry | 273 | 3011 |
| Final / sampled peak | 288 | 2996 |

Kernel reported 3,285 MiB total; rounding is independent. Guest requested 8,170 MiB logical heap; final lazy coverage 249 chunks (~15 MiB upper bound, 12 on fault, 237 before SVCs, 13 repeats). Final system resource 356/32,768 KiB, runtime heap high-water 41,604 KiB of 80 MiB, GPU driver memory 24 MiB. Samples do not establish instantaneous peak or gameplay budget; virtual reservation is not physical RAM.

## First reproducible blocker

- Guest thread 669 (main), data abort desc 0x101, ESR 0x92000005.
- PC `main+0x69c020`, LR `main+0xe5bf80`, FAR `0x20`, X9 zero. The logged faulting instruction decodes as a load of X8 from X9 + 0x20.
- Reported caller frames: MAIN +0xe5bf80, +0x69a6a8, +0xca85bc, +0xca8484; SDK +0x1374f8; RTLD +0x8c.
- Immediately preceding context: NVN bootstrap resolves DeviceInitialize and DeviceGetProcAddress; device initialized; another guest thread created. Ordering alone does not establish causality.
- No failed physical map in final report and ~2,996 MiB free. No evidence that this particular fault is OOM.

The follow-up traces X9 to the MAIN global at `+0x37be900` and corrects the NVN2 version mismatch for the pinned SDK. The store into that global and the console result with the new runtime remain to be verified. See the [NVN2 boot analysis](nvn2-boot-2026-12-10.md).

## Acceptance boundary

This is direct physical evidence of original game code executing and initial asset access, not a playable Switch 1 port, a complete boot, or a performance benchmark. A successful future menu/race needs a separate physical log and measured gameplay.
