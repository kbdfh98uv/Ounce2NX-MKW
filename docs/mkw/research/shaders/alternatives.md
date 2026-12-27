# Alternatives and ounce-devkit

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../../final-status.md).

## New archive

ounce-devkit-main.zip contains 15 files: README, Dockerfile, install.sh, license/ignore files, four examples (Vulkan clear, GLES triangle, plugin echo and client). MIT root; installed dependencies have own licenses. README says compiler and portlibs from devkitPro unchanged. Installs libounce, OunceVK and libkaihen from ouncebrew pacman repository. Switch2 build uses libounce/switch2_rules, links libounce-compatible -lnx, -lvulkan/-lEGL; Dockerfile installs glslang-tools for Vulkan shaders. The actual libraries are not included in ZIP. No shader ISA decoder, Ampere-to-Maxwell compiler, UAM replacement, Deko3D backend, or Switch1 compatibility implementation in this archive. Do not run install.sh or replace Switch1 toolchain. Useful optionally as reference for generating tiny legal Switch2 Vulkan/GLES test workloads (if hardware available) or studying separate library sources; not needed for current port. No libraries inspected beyond supplied files. Its glslang produces SPIR-V, not native DKSH.

## Compare approaches

| Approach | Assessment |
| --- | --- |
| Existing offline Ryujinx Ampere -> GLSL -> patched uam -> DKSH | Preferred, already integrated with Switch1 resource ABI, cache and runtime; fix missing extraction, concrete emitters and compiler issues. |
| Port nxnative extractor / generic decoder corrections | Best complement, closest MIT upstream. Don't import Metal-specific reflection or GPU code. |
| mkw-recomp independent translator | Strong semantic oracle and targeted source donor where licensed; wholesale GLSL/Vulkan output conversion would require new ABI and backend work. |
| Switch2RECOMP direct GL/Vulkan translator | Runtime translation costs and AGPL/GPL license; useful behavior reference, not main code donor. |
| Direct SASS Ampere -> Maxwell instruction translator | Would require CFG, register allocation, scheduling, resource binding and ISA lowering; no full compatible implementation in supplied archives. Avoid. |
| SPIR-V -> GLSL -> uam | Extra route for specific diagnostic shader; SPIR-V not DKSH, target extensions/ABI need audit; no default replacement. |
| Compile on Switch | Unnecessary CPU/RAM cost, contradicts existing offline architecture. |
| OunceVK/libounce | Switch2 target, not a solution for GM20B. |
| Handwritten GLSL replacements | Useful only for demonstrably neutral optional passes or specific failed shader; preserve bindings and semantics, don't replace entire game shaders. |

Licensing: root MIT Ounce2NX/nxnative/mkw-recomp does not cover every third-party file; retain exact source notices. Switch2RECOMP AGPL v3 with NOTICE, Eden GPL; inspect original permissive upstream for direct reuse. Source references above are snapshot paths, not claims of current upstream HEAD.
