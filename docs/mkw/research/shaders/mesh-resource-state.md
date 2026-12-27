# Native Mesh Resource State Integration

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../../final-status.md).

Status: logical replay capture and GPU service preparation implemented; renderer remains disabled. Implementation commits from 06a8c32 through 9c6efae; targeted test 7dc793f.

## Design

- Each replay queue tracks C0 and C2 revisions separately for task and mesh. UBO extents are resolved directly. Identical SSBO and resource handle writes do not increase revisions. Raw push writes track their own group revision; graphics/compute group mapping is not assumed.
- Verified resident module manifests are scanned once for required C0, C2 and push banks. The service helper prepares only those banks, using the existing immutable fenced constant page. Support, C1 and auxiliary extents remain caller-owned or supplied by the existing executor.
- Cached extents are valid for one recording lease and one logical stage. A new lease clears them. Base-instance changes invalidate C0; changed handles invalidate C2; changed push bytes invalidate push. Saturated revisions deliberately miss. No per-call heap allocation, CPU wait, or GPU command emission in bank preparation. A failed upload leaves caller output untouched, though successful earlier uploads may remain in the page cache.
- C0 = 2048 bytes, C2 = 2560 bytes, push = 2048 bytes: up to 6656 bytes per stage (13312 for both). Warm reuse avoids those transfers when all three are requested and unchanged. This is an arithmetic bound, not a measured hardware speedup.
- Replay rejects malformed fixed-size buffer/handle records before dereferencing them. The existing sticky resource fault remains. No barriers were removed or added to the executor; the existing ordering rules remain unchanged.

## Verification

Reconstructed the exact published binding header (df184bde090edb47afabc7164181236fd8ccc3af), binding C source (7b5a831efe0a822639d1875d3611dd4e9bc53c3e), and targeted test (204464a56f3e1051544a70c3e062f63cb2a475fd) in an isolated host tree, verifying all three Git blob hashes.

The standalone C99 test compiled with -Wall -Wextra -Werror -O2 and passed (one unittest, 0.345 s). A second run with AddressSanitizer and UndefinedBehaviorSanitizer passed. Assertions cover 10,000 warm bank requests with no additional uploads, stage isolation, no-op writes, selective C0/C2 refresh, byte-preserving immutable snapshots, invalid inputs, exhaustion, reset and saturated revisions.

These tests exercise the binding implementation with a simulated upload page. They do not compile the whole runtime, validate the session helper against actual Deko3D, or certify GPU addresses, descriptor lifetime or performance on the console.

## Remaining gates

- Invoke resource preparation from the actual draw path only after validating push-group mapping, support buffer and resource-address lifetime from the real NVN2 ABI; refuse sticky faults and uncertified mappings.
- Restore conventional graphics/compute state and invalidate affected physical binding caches after mesh execution, then certify transitions and resource hazards. No speculative barrier removal.
- Produce the private real shader pack, cross-build with devkitPro/Deko3D, exercise full regression and fence lifetime, and measure on Switch V1.
- Implement indirect and other pending draw variants, and prove full-draw continuation/splitting semantics before enabling them.

Do not advertise mesh capability or claim hardware performance until these gates are met.

## Graphics push bank in the opt-in draw path

MKW's reference captures use graphics selector 0 for data that fragment shaders consume, and a separate compute push group. The NVN recorder already captures these writes for ordinary graphics and compute. Authorized Task and Mesh draws now pass the graphics snapshot and its revision to the existing fenced upload page, even though Maxwell executes both wrappers as compute. The exact paired fragment entry can bind bank 24 through the ordinary graphics path. Texture and image descriptor plans still require their own qualification.

The host routing test gives graphics and compute different revisions and requires both logical stages to select graphics. The plan test accepts the private push bank and rejects invalid operands and the independent C2 descriptor bank. The next physical gate is the private paired geometry with its actual push values and a following ordinary draw. [MKW graphics push capture](https://github.com/adriadam10/mkw-recomp/blob/5675ef1598637ced4f81ca9067e44956a81991ea/runtime/gfx/nvn/api/nvn_api_cmd.c#L365).
