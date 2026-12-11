# NVN2 surface audit (MKW 1.8.0)

Baseline: a1e53ce2c578dcf07a7b74136d783b9d8e326463. SDK identity is pinned in the 917504 profile.
Private analysis was compared locally against both runtime dispatch tables and the bootstrap resolver.
The catalog, original instructions and decompiler output are not distributed.

| Classification | Baseline | After getter adaptation |
| --- | ---: | ---: |
| Runtime entries | 345 | 345 |
| State entries | 204 | 205 |
| S2 stubs | 139 | 138 |
| Ignored entries | 33 | 33 |
| Aliases | 4 | 4 |
| Special resolver | 1 | 1 |
| Absent from tables | 5 | 5 |

Counts describe registration only. MAIN references 730 names; mass lookup is not effective usage. Even non-stub entries may be partial. No menu or gameplay certification follows.

## Event builder

The combined getter is indexed at SDK RVA 0x662120; split getters at 0x662130 and 0x662140. An available assembly anchor for the split offset getter corroborates the 64-bit field at offset 8. The combined getter's indexed decompiler result indicates a pool return and a 64-bit offset output. Its exact instruction listing was not included in the handoff; no original instruction is patched. The runtime composes its own split getters, preserving its opaque object representation. The host test covers default state, an offset above 4 GiB and canaries. Physical execution is not verified.

## Outstanding

Five missing names are associated with cooperative-vector conversion (three) and raw descriptor-table writes (two). Ampere descriptor bytes must not be copied into Maxwell tables without translation evidence. Deferred binding, conditional rendering, mesh replay and media require effective-call and lifetime evidence. Full public-tree and Switch build validation belong to the first-boot workflow.

## Reproduction with private catalog

```sh
python3 scripts/mkw_nvn_surface.py private/catalog.sqlite --output private/nvn2-surface.tsv
```

The script validates the five profile build IDs, rejects duplicate or unknown registration syntax, and separates state, runtime, aliases, explicit stubs, ignored operations and missing entries. Output stays outside the public checkout or in its ignored private directory; it must not overwrite an existing file. Execution remains unknown for every static row. Synthetic tests require no proprietary input.
