<div align="center">

# Ounce2NX-MK

**Mario Kart World on Nintendo Switch 1 — native compatibility research**

[![Status: discontinued](https://img.shields.io/badge/status-discontinued-6B7280)](docs/mkw/final-status.md)
[![Target: MKW 1.8.0](https://img.shields.io/badge/target-MKW%201.8.0-2563EB)](docs/mkw/research/identity.md)
[![Hardware: Switch 1](https://img.shields.io/badge/hardware-Switch%201-334155)](docs/mkw/README.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-64748B)](LICENSE)

[Final status](docs/mkw/final-status.md) · [Project status](#project-status) · [Architecture](#how-it-works) · [Historical documentation](#documentation) · [Research](docs/mkw/research/README.md)

</div>

> [!IMPORTANT]
> **Project discontinued — December 27, 2026.** I have decided to stop developing Ounce2NX-MKW. Other ports have progressed further and are better alternatives for people looking to play; I will not continue this fork. This repository remains available as a historical research reference. There are no planned updates, releases or support. Thank you to everyone who followed or contributed to the project.
>
> This is **not a playable release**. See the [final status and evidence](docs/mkw/final-status.md) for the actual results and unresolved limitations.

> [!NOTE]
> **First game frame verified on Switch V1 (historical main-branch milestone).** [Physical run twelve](docs/mkw/research/boot-12.md) recorded at least 256 NVN presentations and changing color samples from the game texture. The process ran out of memory. Reaching the menu and completing a race remain unverified.

## What is Ounce2NX-MK?

Ounce2NX-MK is an independent, MIT-licensed fork of [traumzip/Ounce2NX](https://github.com/traumzip/Ounce2NX), focused on Mario Kart World **1.8.0**. It aimed to run the game's original ARM64 code on Nintendo Switch 1, translating unsupported instructions and graphics workloads instead of emulating an entire Switch 2.

The original milestone was one complete playable race on a stock-clock, 4 GB Switch V1. It was not reached. **30 FPS was a target, not a demonstrated benchmark.**

No game data is distributed. The project requires a user's own legally obtained dump and a compatible homebrew environment.

## Project status

| Component | Implementation | Evidence |
| --- | --- | --- |
| ARM64 CASP family | Implemented: all eight forms | [Host model tests](docs/mkw/research/casp.md); runtime instruction self-test passed on console; exhaustive CASP contention pending |
| ARM64 PACGA | Native compatibility mix implemented | [Actual NSO scan](docs/mkw/research/pacga.md): 58 SDK sites, zero recognized unsupported words across five modules; runtime self-test passed, actual PACGA context semantics pending |
| Large RomFS | Optional packed image backend | [Portable tests](docs/mkw/research/ounce2nx/romfs-implementation.md); actual 6-part image mounted and guest reads succeeded |
| Memory management | Lazy heap, physical telemetry and zero-page reclaim | [Run twelve](docs/mkw/research/boot-12.md) reclaimed 244 MiB cumulatively and ended below 1 MiB free. The revised diagnostic counts shared chunks once. The memory limit remains a blocker. |
| Shader extraction | BAHS reader, SARC traversal, stage census | The [experimental inventory](docs/mkw/research/inventario-11581.md) contains 11,581 keys. All 25 keys saved in run twelve matched local vertex and fragment entries. |
| Ampere → Maxwell | Existing offline translator retained | [Shader research](docs/mkw/research/shaders/README.md) covers the remaining GPU fidelity checks, including the 30 experimental NDSR shaders. |
| Mesh / task shaders | Synthetic task-to-pixel pipeline, bounded fenced arena, revisioned resource banks, lazy conventional state restoration Maxwell synchronization policy and opt-in GPU-sanitized indirect records; NVN2 replay/service integration at source level, actual mesh drawing disabled | [Meshlet Native Compatibility](docs/mkw/research/shaders/Meshlet-Native-Compatibility.md) |
| MKW 1.8.0 profile | Versioned identity profile; actual local deep preflight passed (5 modules, 15 segments) | [Profile and verifier](games/mario-kart-world/README.md); [six synthetic CI tests](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/48183542745) |
| Boot, gameplay and performance | A nonuniform game image was presented on Switch V1 | [Run twelve](docs/mkw/research/boot-12.md) sampled 91 of 96 threads at most. Some GPU allocations failed before the first frame. Menu, racing and sustained performance remain unverified. |

**Final evidence beyond main (22 December):** The later [22 December memory report](https://github.com/kbdfh98uv/Ounce2NX-MKW/blob/e9734ec7ae29da9b727db8ec9f679a2b2402acfb/docs/mkw/research/memoria-2026-12-22.md) on `windows-native-support` records five console logs. In the final run the owner reported seeing the loading screen; the log recorded 272 presentations, approximately 287 MiB of free process memory, and a graphics-driver memory failure. That is not proof of the menu, a playable race, stable performance or correct rendering. Subsequent experimental changes on that branch were not tested on physical hardware; they were not merged into `main`.

The former engineering backlog is preserved in [remaining work](docs/mkw/remaining-work.md). The standalone Mesh diagnostic passed 124/124 synthetic cases; actual game rendering and the remaining paired cases were not certified. No further work is scheduled.

See the [final project status](docs/mkw/final-status.md), [historical development guide](docs/mkw/README.md) and [fork change history](docs/mkw/changelog.md) for the evidence behind these entries.

## How it works

```mermaid
flowchart TD
    A["Own game dump: ExeFS + RomFS"] --> B["PC preparation"]
    B --> C["Native ARM64 rewrite"]
    B --> D["Packed RomFS image"]
    B --> E["Ampere → GLSL → Maxwell DKSH"]
    C --> F["Switch 1 compatibility runtime"]
    D --> F
    E --> F
    F --> G["Cortex-A57 · Horizon · deko3d / Maxwell"]
```

The fork builds on three core ideas:

- **Native CPU execution:** rewrite unsupported ARM64 instructions ahead of execution, rather than using a guest CPU interpreter or JIT.
- **Offline graphics translation:** extract NVN2 shaders on the PC and compile them for Maxwell with the existing Ryujinx-derived translator and patched uam.
- **Memory-conscious execution:** retain lazy allocation and sparse GPU mappings, use a packed read-only RomFS for large file inventories, and reduce working-set pressure where supported.

The current memory work is not a guarantee that MKW fits in 4 GB. The current shader work is not a guarantee of correct rendering.

## Developer quick start

This historical section documents the original development environment. It is not a supported installation guide or a playable MKW release; no maintenance or compatibility updates are planned.

```bash
git clone https://github.com/kbdfh98uv/Ounce2NX-MKW.git
cd Ounce2NX-MKW
```

Use Linux or WSL2 and follow the [toolchain setup](docs/building.md). For contributors with their own verified dump, see the [local analysis workflow](docs/mkw/research/shaders/BAHS-implementation.md).

Portable checks, with the documented Python dependencies and a host C compiler:

```bash
python3 tests/cpu/test_casp.py
python3 tests/cpu/test_pacga.py
python3 tests/shaders/test_agl.py
python3 tests/shaders/test_ndsr.py
python3 tests/romfs/test_packed.py
python3 tests/romfs/test_transfer.py
python3 -m unittest discover -s tests/profile -p 'test_*.py' -v
bash tests/memory/run.sh
```

These checks do not establish a successful Switch cross-build or a playable race.

## Documentation

| Start here | What you will find |
| --- | --- |
| [Final project status](docs/mkw/final-status.md) | Closure, last hardware evidence, branch provenance and unresolved limitations |
| [22 December memory report](https://github.com/kbdfh98uv/Ounce2NX-MKW/blob/e9734ec7ae29da9b727db8ec9f679a2b2402acfb/docs/mkw/research/memoria-2026-12-22.md) | Later physical tests preserved on the Windows branch |
| [Windows-native integration](https://github.com/kbdfh98uv/Ounce2NX-MKW/blob/e9734ec7ae29da9b727db8ec9f679a2b2402acfb/docs/mkw/windows-native-integration.md) | Historical portable-tooling notes from the Windows branch |
| [First physical boot report](docs/mkw/first-boot-2026-12-10.md) | Verified milestones, crash triage, reproduction and limits |
| [Development guide](docs/mkw/README.md) | Historical blocker, repository layout, acceptance criteria |
| [Fork change history](docs/mkw/changelog.md) | Changes specific to this fork |
| [Research library](docs/mkw/research/README.md) | Source comparisons and technical findings |
| [MKW profile](games/mario-kart-world/README.md) | Version-locked 1.8.0 identity profile, local verifier and packaging handoff |
| [Contributing](CONTRIBUTING.md) | Discontinued maintenance policy and historical report rules |
| [Upstream usage](docs/mkw/upstream-guide.md) | Inherited Ounce2NX functionality and prerequisites |
| [Building](docs/building.md) · [CLI](docs/usage.md) · [Profiles](docs/profile.md) | Toolchain and runtime documentation |
| [Licences](docs/licences.md) | Third-party components and notices |

## Upstream and other games

The original Ounce2NX project provides the foundation for this work. Its inherited Pokopia, Mario Tennis Fever and Fast Fusion profiles remain in the tree; this fork has not re-certified them. For upstream downloads and established upstream game instructions, visit [the original project](https://github.com/traumzip/Ounce2NX).

This fork does not represent official upstream support for Mario Kart World.

## Legal

Use your own game dumps and console. Do not upload game files, original executables, shader binaries, encryption keys, generated titles or proprietary assets in issues or pull requests. This project is not affiliated with Nintendo or the game developers. Product and game names belong to their respective owners.

## Credits

Original Ounce2NX by [traumzip and contributors](https://github.com/traumzip/Ounce2NX/graphs/contributors). Additional game-specific research references: [mkw-recomp](https://github.com/adriadam10/mkw-recomp), [nxnative](https://github.com/seedds/nxnative), and [Switch2RECOMP](https://github.com/SwitchRECOMP-Dev/Switch2RECOMP). See [research provenance](docs/mkw/research/README.md) for reuse and licensing boundaries.

- [devkitPro](https://devkitpro.org/), [libnx](https://github.com/switchbrew/libnx),
  deko3d and uam: toolchain, system library and graphics
- [nxnative](https://github.com/seedds/nxnative): the video decoder
  protocol, the Switch 2 shader decoder, the shader extractor's design and
  the CRA archive reader
- Ryujinx's shader library: shader translation
- [Atmosphère](https://github.com/Atmosphere-NX/Atmosphere): kernel
  reference
- [nx-hbloader](https://github.com/switchbrew/nx-hbloader): how game code is
  loaded
- [libvpx](https://chromium.googlesource.com/webm/libvpx): movie decoding
- [AMD FidelityFX Super Resolution 1](https://github.com/GPUOpen-Effects/FidelityFX-FSR):
  upscaling
- Timothy Lottes' FXAA 3.11: the anti-aliasing algorithm
- [borealis](https://github.com/xfangfang/borealis): the settings app and
  desktop app UI
- [hacBrewPack](https://github.com/gayhearts/hacBrewPack) and
  [Mbed TLS](https://github.com/Mbed-TLS/mbedtls): NSP packing
- [IBM Plex](https://github.com/IBM/plex), [stb](https://github.com/nothings/stb),
  [SDL2](https://libsdl.org),
  [python-build-standalone](https://github.com/astral-sh/python-build-standalone),
  the [AppImage runtime](https://github.com/AppImage/type2-runtime) and the
  .NET runtime

Licence texts: [docs/licences.md](docs/licences.md).

## License

MIT, see [LICENSE](LICENSE).

