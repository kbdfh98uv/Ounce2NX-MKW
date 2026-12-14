# Reference research — 2026-12-07

Source basis: user-supplied snapshots, not a live checkout. ZIPs contain 7,929 files in total; inventory and targeted technical review, not an exhaustive line-by-line audit. Archive hashes establish provenance, not upstream commit IDs. No third-party implementation imported or executed during this review.

| Snapshot | Files | SHA-256 | Root license |
| --- | ---: | --- | --- |
| nxnative-main.zip | 4157 | `430a0c5633b4a34286b64b3f3983f9bd50efed8a44cdcdb61eb4fea9a0caf6f3` | MIT, seedds |
| mkw-recomp-main.zip | 1795 | `02f6246d3eb58fd82e42c6f3201bbd6ed4bb248004ed267cd4bb433eb261f078` | MIT, Adrià |
| Switch2RECOMP-main(1).zip | 1977 | `bcf48d80d3522cd4a08c11625c9a71ef0427509368bd232f77f7ca9452f9e520` | AGPL v3 + NOTICE terms |

- [nxnative: native execution findings](nxnative.md)
- [mkw-recomp: game-specific implementation and patches](mkw-recomp.md)
- [Switch2RECOMP: instruction and graphics reference](switch2recomp.md)
- [Integration decisions and tests](integration.md)
- [Compute constants, indirect dispatch and queue isolation](compute-constants.md)
- [NVN2 deferred handle timing and replay](nvn-deferred-handles.md)
- [PR #1 menu port, compatibility decisions and tests](pr1-menu-integration.md)
- [Known reference identity for MKW 1.8.0](identity.md)

## Reuse rules

Read the relevant reference first rather than re-discovering established behavior. For compatible MIT components, reuse code selectively and preserve copyright and license text, record source archive/path and changes. Root licenses do not automatically cover bundled dependencies. Do not import AGPL/GPL Switch2RECOMP code into the MIT runtime without an explicit licensing decision; use public behavior descriptions and independently written tests/implementations, or the original permissively licensed component upstream. Never copy game-derived assets, generated code, shader binaries or private dumps.

The upstream snapshots report results on PC/Mac; none establishes gameplay, memory fit or FPS on Switch V1. Every proposed transfer remains unvalidated on this hardware.

## Upstream Ounce2NX implementation study

[Ounce2NX v0.1.3 study](ounce2nx/README.md) — exact supplied ZIP; confirmed RomFS entry cap and mesh/task gaps, native CPU rewriting, memory, shaders and all three profiles. Read before implementation.

## Ampere-to-Maxwell deep dive

[Shader research](shaders/README.md): reproduced missing BAHS extraction; source maps, compute limits, mesh and devkit assessment. Read before changing shader tools.

## CPU boot blocker

[CASP research](casp.md): reproduced the reported opcode rejection, investigated native 128-bit atomic lowering and alternatives. Implementation published; host model tests pass; hardware and actual dump validation pending.

## Actual local 1.8.0 inventory

[Local analysis evidence](local-inventory-180.md): module identity, RomFS, all-stage shader census, NDSR gap and SDK PACGA findings; limitations of raw magic scan and old Python classifier. Use this before deciding new patches.

## PACGA implementation and actual NSO scan

[PACGA evidence](pacga.md): native compatibility mix, actual SDK context-use observations, full current C scan and successful host apply on all five local 1.8.0 NSOs. Physical validation remains pending.

- [Key local research index (2026-12-08)](local-research-2026-12-08.md): private archive fingerprint, shader census and incomplete CPU research, with explicit limitations.

## Physical MKW evidence

[2026-12-10 first physical guest execution](../first-boot-2026-12-10.md) supersedes the earlier pending-boot status: local identity, packed RomFS, lazy heap and initial guest execution were demonstrated on Switch V1. Current failure is a null-pointer data abort in MAIN; no gameplay yet. Historical source studies retain their original scope.
