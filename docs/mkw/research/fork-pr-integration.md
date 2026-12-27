# December 11 fork/PR integration and private pack review

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../final-status.md).

Inputs: the owner-supplied MIT Ounce2NX snapshots (Zelda EVT150, Fire Emblem experimental runtime 0.1.4, Bananza) and the five PR snapshots. All source changes here are selective; the private game-derived pack, pseudocode and databases are not committed.

## Integrated

- PR fix-bindless-txq-size: pooled bindless TXQ size query requires three integer source operand types (texture index, sampler index, LOD). Added its synthetic Ampere instruction-stream translator selftest and wired it into the real translator selftest.
- PR shader-perf: exact-input translation reuse, adapted to the MKW control-metadata invalidation rules. Scope is one current pass (never reusing a stale artifact). Hash code and C1 independently, include all translator options, preserve each output key and completion journal, propagate failed representatives.
- Fire Emblem: previously reused finalized-pool backing may still be required by the game; retire its candidate record, retain its reuse bitmap and never evict it on a failed allocation. This removes a destructive emergency path, rather than pretending to gain physical RAM.
- Reclaim threshold and boot message now share the 768 MiB constant. The eighth log printed 512 although the implementation used 768.

## Actual private pack

Read-only inspection of owner pack: 11,576,752 bytes; SHA-256 c2d38a80afe6cf20741f89ea0a43d212589b62873201ad51d5e19b8307eca2a4. Index sorted, all 3893 entries within bounds, no overlaps, all DKSH magic present. Stage census: VS 483, PS 3300, CS 110; no mesh/task entries in this conventional pack. This is structural validation, not proof of correct shader execution or complete RomFS inventory. Rebuilding with the corrected translator and compiler is needed to benefit from TXQ typing changes; the provided binary pack is not changed by editing source.

## Additional evidence, not yet integrated

- Fire Emblem SDK decoder alternatives match MKW's actual SDK exports: VP9 transfer-memory and remote-memory initialization, ImageTilingMode image preference, image-pool initializer without CodecMode, submission-ready event returned directly. The private SDK pseudocode corroborates the 0x260 decoder object, 64-byte preference and event at +8. Subsdk0 also imports native decoder images. Porting only alternate names would leave that GPU image path incomplete; it needs actual frame upload, object lifetime and synchronization as well as ABI selection.
- Zelda EVT149: a command-ring/mailbox deadlock when CPU signaling is needed before a long GPU frame can drain; spill slices are a possible solution. EVT149 reportedly did not need spill slices during its successful hardware run, so this is not hardware certification of the spill path. EVT150 adds diagnostics.
- Loose-file extraction and KPKA PRs: relevant to host extraction; KPKA targets RE Engine containers and is not evidence MKW uses that format. The MKW extraction pipeline already has engine-specific SARC/agl support and must not be replaced wholesale.
- SMAA/upscaler PR: secondary rendering feature, not an initialization fix. Fire Emblem's game-specific display/texture slimming and shader replacements require exact MKW sizing/use analysis before activation.
- No original NSO bytes, private shader binaries, keys or logs are published here. No first guest frame, video playback, new RAM peak or FPS is certified.
