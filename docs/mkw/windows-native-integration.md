# Windows-native integration — MKW 1.8.0

This branch starts from `main` and **must preserve** the existing first-through-ninth physical boot fixes and the tenth-boot candidate. Do not replace `src/runtime`, `src/game`, `games/mario-kart-world`, or the existing MKW test suite with files from the Windows fork.

## Boundary

The Windows fork supplies host-side build, packaging, GUI and portable-distribution tooling. Its workflow still builds the ARM64 Switch runtime on a Linux CI runner. Windows-native *host tools* do not imply that the Switch ARM64 runtime can be built locally on Windows without devkitPro or other cross-build dependencies.

## Integration gates

1. Port Windows-only host tools selectively, retaining the MKW-specific `mkw-first-boot`, `mkw_first_boot.py`, `sdftp.py` and 917504 profile.
2. Verify that Windows path handling and tool discovery work without WSL.
3. Build the ARM64 runtime from this branch, not from the donor fork, and pair the runtime with the same-commit `game.ini`.
4. Validate the portable bundle in a clean Windows runner.
5. Confirm the resulting runtime and profile retain all 19 tenth-boot patches, including 11 worker hooks and the 195-word cave; reject the retired global-core hook.
6. Only then stage the new NSP and INI. Do not delete packed RomFS parts, shaders or save data.

**Status:** branch created; host-tool integration and Windows runtime/bundle validation not yet completed. No tenth physical boot has been performed.
