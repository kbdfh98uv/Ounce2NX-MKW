# SDK21 decoder adaptation (MKW 917504)

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../final-status.md).

Both the eighth and ninth boots logged 21/27 required decoder hooks. The supplied private symbol database for the exact SDK contains the VP9 transfer-memory and remote-memory initializers, ImageTilingMode image preference, pool initialization without CodecMode, and submission-ready event returned directly. It does not export CalculateVp9DecoderWorkBuffer. The loader now checks four alternative ABI families and requires that legacy work-size query only when there is no modern initializer. Required common operations and event/thread helpers remain mandatory.

Selective adaptation from the MIT Fire Emblem Ounce2NX snapshot:
- VP8/VP9 modern argument adapters call the existing libvpx-backed decoder, not a fabricated successful initialization.
- Actual pictures are reference-held while NV12 is converted to RGBA/BGRA; native image handles include a pool incarnation, and finalized pool indexes cannot be recycled while live decoder registrations still reference them.
- Native video texture creation preserves the existing camera ABI/route. Real decoded generations refresh the owned Maxwell image; initial zeroed backing is not a decoded frame. Reuse the uncached texel staging block. Prior queue work and the upload use bounded fences; later consumers invalidate the image cache. An upload failure refuses the submit, not silent success.
- The worker starts only after first guest decoder request, on the existing supervisor. libvpx concurrency respects the real kernel thread budget, retaining spare slots where possible.

## Checking the original loader path

~~~sh
python3 -I tests/profile/verify_mkw_decoder.py /path/to/exefs
~~~

The [private probe](../../../tests/profile/verify_mkw_decoder.py) checks the five
IDs and 15 segments, then runs the C loader, rewriter and decoder installation
on RAM copies. It uses distinct placeholder destinations for the functions.
The matching SDK exported all 21 common operations, five variants in the four
ABI families and nine helpers. The 77 matching entries out of 97 in the
cross-version table all branched to the expected stub, index and target.
The absent historical spellings explain the earlier diagnostic.

Removing a required operation, a complete ABI family or a required helper
from the in-memory symbol tables gave 33 rejections before installation.
Each modern VP9 initializer also passed alone. Omitting the optional
thread-name helper passed. The same checks ran with ASan and UBSan.

## Image lifetime and ARM64 regression

At `a139921` a released slot still reported its last generation. Two
decoded pictures yielded 1 and 2 even after release. Empty end of stream
reported 3. No picture was readable in any of these states. For a texture
that had missed the corresponding upload, `native_video_sweep` could
therefore insert fences on every queue and allocate staging at each
submission before discovering the missing picture. The effect on console
timing is unknown.

The generation query now checks for a live picture under the decoder lock.
Only a filled buffer containing a picture advances the upload generation.
An empty end of stream still completes its sync point. A final packet
carrying a picture remains visible. The existing conversion path takes a
reference after waiting in case the owner has released the slot.

~~~sh
make -C app FRONT=game
PATH="$DEVKITPRO/devkitA64/bin:$PATH" python3 -I tests/cpu/verify_vp9.py build/o2n-game.elf
~~~

The [ARM64 regression](../../../tests/cpu/verify_vp9.py) runs the linked
decoder, libvpx, image conversion, worker and notifier under Unicorn 2.1.4.
It uses two synthetic 32×24 VP9 key frames, overwrites their input after
submission, checks all RGBA and BGRA pixels, timestamps, sync and event
order, release, end of stream, pool reuse, both initialization ABIs and
unregistration. It also injects thread creation result `0x10801` separately
for the worker and notifier. Each case fails initialization. If the 96 KiB
conversion check cannot allocate scratch memory, both decoder logs now
report the skipped check.

The host supplies cooperative scheduling, OS calls, events, allocation and
logging. In-game playback, real scheduling, GPU copies and guest presentation
remain unverified. Retiring queues for an actual picture can still time out
if a queue waits for future CPU signaling. AV1, H.264, HDR, encrypted input
and alias image pools remain unsupported.
