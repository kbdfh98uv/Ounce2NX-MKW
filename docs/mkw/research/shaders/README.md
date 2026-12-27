# Ampere -> Maxwell study, 2026-12-07

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../../final-status.md).

For the current MKW 917504 experiments see [NDSR](ndsr-hmma-validation.md), [JIS1](jis1-pool.md) and [indirect memory and mesh validation](ventanas-y-mesh.md). The earlier study follows.

Scope: all five user-supplied source archives, focused on extraction, decoder, intermediate representation, shader compiler, resource ABI, pipeline, and game-specific evidence. 8,942 non-directory entries inventoried, not a line-by-line audit of dependencies. No proprietary game data or code imported. No implementation change in this commit.

| Snapshot | Files | SHA256 |
| --- | ---: | --- |
| Ounce2NX-main.zip | 998 | ebc2f77ab408a5edb59d3aa7d28bc1d470c96c31ea1ff82aaa9359187620d5f2 |
| nxnative-main.zip | 4157 | 430a0c5633b4a34286b64b3f3983f9bd50efed8a44cdcdb61eb4fea9a0caf6f3 |
| mkw-recomp-main.zip | 1795 | 02f6246d3eb58fd82e42c6f3201bbd6ed4bb248004ed267cd4bb433eb261f078 |
| Switch2RECOMP-main(1).zip | 1977 | bcf48d80d3522cd4a08c11625c9a71ef0427509368bd232f77f7ca9452f9e520 |
| ounce-devkit-main.zip | 15 | d3521903faa443f66fa3ad0351bbbc8ff01c7fb7bff303703de2e79f71c43be4 |

Verified archive blobs match fork HEAD d0ad3ed exactly: extractor 5ea571e, builder 5473cd5, xlate Program.cs ea4c866, uam patch 8fdf5a4, nvn_dk.c c16b736, nvn.c 7e36cf5, packer c8989e7.

- [Extraction gaps, test reproduction and source map](extraction.md)
- [Decoder, compiler and shader ABI](translation.md)
- [Compute and mesh/task strategy](compute-mesh.md)
- [Devkit and alternatives](alternatives.md)
- [Actionable implementation and acceptance](implementation.md)

Key confirmed result: BAHS reader absent; two synthetic BAHS containers yield 2 records each in nxnative and 0 in Ounce2NX with no skip report. nxnative's 8 BAHS tests pass. Its shared-memory rewrite Python suite: 6 cases, 4 pass, 2 skip (Metal environment unavailable). These are host tests, not GPU execution. No .NET, uam or devkitPro in this local environment, no local game dump. No MKW shader has been compiled to Maxwell here.

Decision proposed: preserve offline Ryujinx/nxnative -> GLSL -> patched uam -> DKSH -> deko3d. Port missing container extraction first. Then actual 1.8.0 census, classify failures and fix only what evidence requires. Mesh/task need a separate fallback; don't claim they're implemented. 48 KiB shared memory is NOT automatically unsupported on Maxwell; test native dispatch first.

## Implemented

[BAHS and census implementation](BAHS-implementation.md) — adapted reader, stage census, Build ID guard, nine passing host tests. Real MKW extraction/compilation pending.

## NDSR follow-up

[NDSR Native Integration](NDSR-implementation.md): bounded reader, reference comparisons, host tests and targeted validation plan. Real NDSR package extraction and DKSH compilation pending.

## Meshlet Native Compatibility

[Implementation foundation](Meshlet-Native-Compatibility.md): bounded batching, stable compaction, targeted capture and remaining translation/runtime requirements.

- [Synthetic hardware certification](mesh-hardware-certification.md) — standalone Switch V1 harness and evidence gates.

- [Real MKW mesh shader pack](mesh-real-pack.md) — targeted BAHS capture, private translation, explicit review and exact pixel provenance.
