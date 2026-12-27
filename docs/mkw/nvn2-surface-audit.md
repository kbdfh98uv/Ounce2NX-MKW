# NVN2 surface audit (MKW 1.8.0)

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](final-status.md).

Baseline: a1e53ce2c578dcf07a7b74136d783b9d8e326463. SDK identity is pinned in the 917504 profile.
Private analysis was compared locally against both runtime dispatch tables and the bootstrap resolver.
The catalog, original instructions and decompiler output are not distributed.

| Classification | `08f8e89` | With `DrawTexture` replay |
| --- | ---: | ---: |
| Runtime entries | 339 | 340 |
| State entries | 205 | 205 |
| S2 stubs | 137 | 137 |
| Ignored entries | 33 | 33 |
| Explicitly unsupported commands | 9 | 8 |
| Aliases | 4 | 4 |
| Special resolver | 1 | 1 |
| Exact-build native CPU forwards | 2 | 2 |
| Missing routes | 1 | 1 |

Counts describe registration only. MAIN references 730 names; mass lookup is not effective usage. Even non-stub entries may be partial. No menu or gameplay certification follows.

## Event builder

The combined getter is indexed at SDK RVA 0x662120; split getters at 0x662130 and 0x662140. An available assembly anchor for the split offset getter corroborates the 64-bit field at offset 8. The combined getter's indexed decompiler result indicates a pool return and a 64-bit offset output. Its exact instruction listing was not included in the handoff; no original instruction is patched. The runtime composes its own split getters, preserving its opaque object representation. The host test covers default state, an offset above 4 GiB and canaries. Physical execution is not verified.

## Outstanding

The remaining missing route is `nvnCommandBufferConvertCooperativeVectorMatrix`. The two device-level matrix helpers have exact-build CPU [forwarding](research/native-cpu-nvn.md). Texture and sampler [descriptor-table writes](research/native-descriptor-write.md) accept recognized Maxwell descriptors. Arbitrary Ampere and GPU-generated descriptor payloads still require translation. Eight commands are explicitly unsupported: seven Transform Feedback operations and `SetProgramSubroutines`. `DrawTexture`, conditional compute and conditional copies have Maxwell replay paths awaiting physical qualification. [Deferred handle arrays](research/nvn-deferred-handles.md) now have submit-time capture and conventional replay. Deferred buffer ranges, deferred push constants, mesh replay and media still require evidence. [Conditional replay](research/conditional-engines.md)

## Reproduction with private catalog

```sh
python3 scripts/mkw_nvn_surface.py private/catalog.sqlite --output private/nvn2-surface.tsv
python3 scripts/mkw_nvn_surface.py --reports-zip private/MKW-INFORMES.zip --output private/nvn2-reports-surface.tsv
```

The ZIP mode reads `inventory.json` and `catalog/nvn2.tsv` directly. Both modes compare the five profile Build IDs and require all 731 unique names and indices. The script distinguishes S2 stubs, explicitly unsupported command handlers and exact-build native CPU forwards from regular registrations. Output stays outside the public checkout or in its ignored private directory, at a new path. Execution remains unknown for every static row. Synthetic tests require no proprietary input.

## Resolved pointer references (not execution)

The private MAIN bulk resolver at RVA 0xdd0da0 has 731 recoverable named destinations, corroborated by the SQLite strings and RELATIVE relocations. Excluding the resolver itself, the union of the native and Ghidra slot reference indexes yielded 278 referenced API slots and 8,344 reference sites (sum per API), not 8,344 calls. The other 453 slots had no indexed reference outside the resolver, which is not proof of non-use. Indirect aliases, missing references and decompiler errors remain possible.

Run the optional cross-reference mode on the extracted private handoff:

```sh
python3 scripts/mkw_nvn_surface.py private/exefs-handoff.sqlite --pseudocode-root private --resolver-rva 0xdd0da0 --crossrefs-output private/nvn2-slot-refs.tsv
```

The resolver's pseudocode is loaded by its exact function index, and coverage must match all catalog names. The output reclassifies each API against the current checkout. A runtime entry is not necessarily complete: for example, the new stencil cull path is a native candidate awaiting physical certification. No private TSV is included in this commit.
