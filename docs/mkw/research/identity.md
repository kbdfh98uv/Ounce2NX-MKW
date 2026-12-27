# MKW 1.8.0 reference identity

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../final-status.md).

Sources: nxnative `dm/games/0400C3F00006E000/game.tsv` and its README section 1.8.0; mkw-recomp `recomp/versions.py` and `recomp/README.md`. These are published reference metadata, **not a verification of the user's dump**.

- Display version 1.8.0, numeric update 917504; SDK 21.4.0.
- Main NSO starts with NSO0; build ID field starts at 0x40. mkw-recomp detects its first 8 bytes; nxnative records 16-byte prefixes. Compare using the Ounce2NX parser's actual convention and reject mismatches; also inventory any rtld present.
- mkw-recomp calls the internal runtime version 180, not the numeric update identifier.
- RomFS version marker begins with `System/Resource/ResourceSizeTable.Product.180.`; reference file count 206202 is secondary evidence, not sufficient for matching versions. nxnative also checks `Movie/StaffRoll_00.webm`.
- nxnative describes a 1.8.0 subsdk0 movie player and subsdk1 C library, whereas mkw-recomp's versions.py comment describes subsdk1 as nnEcli. Do not resolve this naming discrepancy by guessing; inspect imports/exports locally.

| Module | Reference ID prefix (16 bytes) |
| --- | --- |
| main | d00e4f399e411d0613aa8d26b1c02fef |
| subsdk0 | 746302f49f095cfca3d2188423c2bd77 |
| subsdk1 | 8dec9c0b1bed821364e77b10a07b9a28 |
| sdk | 7a68b13d88183767fb9c7babffe89f3d |

Do not describe the profile as dump-verified until the local verifier passes against the matching ExeFS and RomFS. Preserve the generated installable title ID (distinct from the original game program ID). Do not commit local paths or binaries.

## Local evidence (2026-12-08)

The [local inventory report](local-inventory-180.md) records all four reference prefixes, full Build IDs including rtld, locally verified segment hashes, the Product.180 marker and 206202 files. This remains evidence from the supplied report, not an independent inspection of the original dump. A versioned profile is now committed at games/mario-kart-world/ with numeric version 917504 and all five full Build IDs. The generated Ounce2NX title ID is stored in profile.ini and must not be regenerated. Run scripts/verify_mkw_identity.py against the original local ExeFS/RomFS before calling the profile dump-verified; CI currently covers synthetic fixtures only.
