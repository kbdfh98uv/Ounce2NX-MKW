# PACGA compatibility lowering and actual MKW 1.8.0 NSO scan

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../final-status.md).

Implemented in [3f99e0c](https://github.com/kbdfh98uv/Ounce2NX-MKW/commit/3f99e0ce23368fea2c38a6ea9e88593b2f13158d), following user approval. This is deterministic compatibility, NOT authentic hardware PAC, NOT a secure MAC. The original APGAKey is not available. Do not use the mix for security-sensitive new software, external verification, or cross-implementation interoperability. Existing guest comparison branches are preserved, not forced to pass.

## Basis and observed use

ARM PACGA receives Xn (register 31 means XZR) and Xm (31 means original SP) and returns a 32-bit value in bits 63:32 of Xd, low half zero. Xd=31 discards the result. See https://www.scs.stanford.edu/~zyedidia/arm64/pacga.html and the Arm reference.

Adapted the mix from MIT-licensed mkw-recomp's runtime/cpu/cpu.h rt_pacga; its lifter.py documents 58 SDK 1.8.0 sites. Source archive mkw-recomp-main.zip SHA-256 02f6246d3eb58fd82e42c6f3201bbd6ed4bb248004ed267cd4bb433eb261f078. [MIT notice](pacga-license.txt). Reference code is converted to ARMv8.0 native emitter, not called as C from the guest.

Actual user-provided five NSOs were read privately; all five decompressed text segment SHA-256 values matched their NSO header hashes and Build IDs matched the prior inventory. No original or rewritten binaries or context disassembly are published. LLVM local disassembly of the SDK found 58 PACGA in five nearby groups of 14, 14, 2, 13 and 15. Observed paired context-save/restore paths compute codes over register state and compare the stored value with a recomputation; inputs include a thread/stack-derived modifier, and some chains use a prior code as modifier. This supports the deterministic local-compatibility model. It is not proof of all control-flow paths, persistence or cross-process behavior. Tests on the actual context routines and hardware are required; they are especially relevant because the stub uses 16 bytes of writable guest stack below the current SP. Other PAuth instructions still use the existing identity policy.

## Actual classifier and apply results

Reconstructed baseline C from the upstream archive and previously published CASP changes, verified Git blob SHA f8fa5de9f82fe8764a9c27e5c86de6658191e5c6 against the exact fork baseline ff0de0b; compiled baseline and new C with host cc C11 -O2 -Wall -Wextra -Werror. Scanned every aligned word of decompressed NSO text with the actual C classifier, scale_ticks=true, no Python prefilter. Ran o2n_rewrite_apply on copies in host RAM at synthetic addresses with patch arena 64 MiB from module base. This validates classification, sizing, emission and branch construction, not actual console mapping/execution.

| Module | Text words | Rejected baseline (CASP already implemented) | Rejected after PACGA | Host apply | Actual emitted words |
|---|---:|---:|---:|---|---:|
| main | 11455120 | 0 | 0 | success | 364582 |
| rtld | 2512 | 0 | 0 | success | 56 |
| sdk | 2162636 | 58 | 0 | success | 23759 |
| subsdk0 | 135432 | 0 | 0 | success | 1213 |
| subsdk1 | 657028 | 0 | 0 | success | 12090 |
| Total | 14412728 | 58 | 0 | 5/5 | 401700 |

The exact current scan confirms the pre-CASP report's PACGA count and that the six valid CASP are no longer rejected. No additional recognized unsupported words were found despite removal of the former Python prefilter. This is not an exhaustive ISA validator; unrecognized encodings, code/data ambiguity, runtime-generated or dynamically loaded code are not certified. Total recognized rewrite sites 197145 (including 58 PACGA). Total reserved patch words 882538; actual use above is per-module at synthetic layout. PACGA uses 16 words per observed SDK site (3712 bytes total), upper bound 17 per site; discarded XZR destination uses one branch. Existing scratch-stack convention, no helper call, TLS, external dependency or flag-changing instruction. All source registers preserved except destination, including overlapping operands; SP reconstructed before calculation.

## Tests

- python3 tests/cpu/test_pacga.py: 2/2 methods in 1.668 seconds. 32768 register encodings, three data cases each (98304 model executions), preservation of all non-output registers/SP and branch range/capacity/error checks. Model decodes the emitted words; not an independent ARM emulator. No claim of cryptographic equivalence.
- Compared emitted machine code against the exact baseline for all 65536 valid CASP encodings; byte-identical. Updated existing CASP test Stats layout to seven categories. The original CASP unittest suite was not rerun here.
- LLVM disassembled the reported PACGA opcode's 16-word stub for Cortex-A57 as valid ARMv8.0 instructions. The console self-test includes normal, destination-alias, XZR and SP cases, known expected result and equality check; host scan/apply of its 79-word blob passed with 245 of 1024 patch words used, 5 PACGA sites. Console self-test not executed.
- Published blobs match local tested rewrite.c 397d51d906da226c09624f793fd45bda39a50933, rewrite.h bfb9cd4c14f7a50417b4832d69af3ef972912796, test_pacga.py 32d35d5026aaab5b43ece7052de31809e1421f44.

No full devkitPro cross-build or Switch execution was performed. Next: NDSR reader, version-locked profile, complete shader build and actual boot; validate context switches and saved-context checks. Do not report the game as bootable or playable on the basis of this scan.
