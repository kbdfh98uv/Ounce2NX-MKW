# Selective fork integration for the eighth physical boot

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../final-status.md).

## Provenance

Owner-supplied snapshots (not a verified Git history):
- Ounce2NX-main(1)(1).zip SHA-256 a37ecf8f59b69bbfa6c048401b63e3f0102c6584cf0ad5ec4940e40cb0ae9e28
- Ounce2NX-bananza.zip SHA-256 c29d7f500ccb5e3ee6de20dbd9404a20a4fff9173ca57fe7c712376edf8e33a1

Both root licenses are MIT, Copyright (c) 2026 Ounce2NX contributors, matching this repository's LICENSE. The adapted code is marked at its source. No private assets or original-game code are imported.

## Adapted changes

| Reference paths | Local adaptation | Physical acceptance |
| --- | --- | --- |
| both src/runtime/boot.c: boost_threads | request the real pm:shell thread boost before closing sm and log the before/after resource limit; no synthetic success | measure the resulting limit and pass the previous failed thread creation |
| Bananza src/runtime/gate.c, reclaim.c | one atomic handle/state word; StartThread clears the unstarted state before entering the kernel; skip only known unstarted InvalidState threads and repeat checks after pausing the others; refuse a newly discovered thread | actual reclaimed bytes without corruption or missed running threads |
| main src/runtime/nvn_dk.c: share_range, share_leave, share_spans | use 256 KiB windows for eligible disjoint regular pools at most 64 KiB, only if all window pages are already resident; maintain member offsets, cache attributes, pinned spans and reference lifetime | fewer GPU blocks; log actual joined pools and driver status |
| boot memory pressure | start the existing zero-page reclaimer at 768 MiB free instead of 512 MiB; during pre-guest-frame boot permit faster urgent retries | lower measured physical peak and no invalid memory reads |

Seventh-run small-pool census: 1711 logged small pools in the lazy range; 256 KiB address bins could theoretically avoid 1158 blocks if all members were eligible, resident and simultaneously live. This is an upper bound, not a measured saving; shared windows also pin resident gaps that would otherwise be eligible for reclamation. The profile is opt-in and can be disabled with gpu_pool_share_kib = 0. Driver transfer memory remains 24 MiB.

## Not imported

Full compressed-memory packing, reserve allocation and headroom changes, additional graphics and shader changes are not yet integrated. Packing needs a separate fault-path and SVC coherency audit; an emergency reserve trades away available memory and is not a substitute for reclamation. EVT-specific patches and optimization settings cannot be assumed correct for MKW 1.8.0. No FPS or actual guest draw is certified by these changes.

## Validation

Host regression exercises tracked thread state, slot reuse, second pause checks, census changes and overflow, shared block lifetime, real subrange GPU offsets, pinned spans, overlap/cold-window rejection, and failure fallback. Synthetic tests do not certify firmware behavior. Cross build, public tree and profile validation are required before a physical run.

## Eighth physical result and ninth probe

The eighth physical run retained the 96-thread limit even though the pm:shell request succeeded; a second identical CreateThread failure was followed by the SDK abort. The thread-state correction did allow 46 MiB to be reclaimed in seven passes with nine pauses (versus zero bytes previously). The last sampled RAM was 3144 MiB used / 140 MiB free. The observed 2152 GPU blocks were unchanged because the profile generator omitted gpu_pool_share_kib. Commit 5226ee7 and its parent fix that path; the profile and runtime workflows passed.

The ninth build changed the global count to three and started emitting the 256 KiB window. It regressed at MAIN+0x5d01c4. The [tenth profile](native-core-budget.md) restores six logical cores and limits only the selected job pools. The first four guest allocations exceed the sharing member limit. Later sharing savings remain unmeasured.
