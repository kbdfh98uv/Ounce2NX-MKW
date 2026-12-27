# Contributing to Ounce2NX-MKW

> [!IMPORTANT]
> Development ended on 2026-12-27. This repository is retained as a historical reference, not a supported or playable port. There are no planned releases, support or feature reviews. See the [final project status](docs/mkw/final-status.md).

The original reporting and contribution guidance is preserved below for historical reference; it is not an invitation to submit new fixes or continue the port.

Thanks for your interest. This is an experimental fork targeting Mario Kart World 1.8.0 on Switch 1, not a finished game port.

## Report a concrete issue

Include the fork commit, game display version and verified module Build IDs, tool versions, reproduction steps, and the exact sanitized error. For console issues, include model, firmware, clock settings, resolution, and the stage at which execution stops. For shader issues, include the stage, key, compiler version and diagnostic rather than original shader data. Clearly label observations from upstream vs this fork.

Never attach original NSOs, ROMs, NUP/NSP/XCI files, keys, proprietary shaders, generated packs or private paths. Keep game data local. Use a minimal synthetic reproducer when possible.

## Code contributions

- Read [AGENTS.md](AGENTS.md) and [development guide](docs/mkw/README.md).
- Keep fixes focused on reproducible compatibility failures. Preserve existing profiles and upstream directory layout.
- Include tests and report what was actually executed. A successful host test is not proof of hardware behavior.
- Record source provenance and preserve applicable copyright/licence notices. No game-derived code or assets.
- Run `make check-public` before publishing changes. Follow the [build guide](docs/building.md) for runtime builds.

For general upstream Ounce2NX usage, see [the original project](https://github.com/traumzip/Ounce2NX). This fork is no longer actively triaging issues.
