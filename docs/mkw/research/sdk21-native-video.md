# SDK21 decoder adaptation (MKW 917504)

The eighth boot logged 21/27 required decoder hooks. The supplied private symbol database for the exact SDK contains the VP9 transfer-memory and remote-memory initializers, ImageTilingMode image preference, pool initialization without CodecMode, and submission-ready event returned directly. It does not export CalculateVp9DecoderWorkBuffer. The loader now checks four alternative ABI families and requires that legacy work-size query only when there is no modern initializer. Required common operations and event/thread helpers remain mandatory.

Selective adaptation from the MIT Fire Emblem Ounce2NX snapshot:
- VP8/VP9 modern argument adapters call the existing libvpx-backed decoder, not a fabricated successful initialization.
- Actual pictures are reference-held while NV12 is converted to RGBA/BGRA; native image handles include a pool incarnation, and finalized pool indexes cannot be recycled while live decoder registrations still reference them.
- Native video texture creation preserves the existing camera ABI/route. Real decoded generations refresh the owned Maxwell image; initial zeroed backing is not a decoded frame. Reuse the uncached texel staging block. Prior queue work and the upload use bounded fences; later consumers invalidate the image cache. An upload failure refuses the submit, not silent success.
- The worker starts only after first guest decoder request, on the existing supervisor. libvpx concurrency respects the real kernel thread budget, retaining spare slots where possible.

Tests: synthetic ABI group selection and handle encoding boundaries. Existing memory/shader/profile regression suite and a runtime cross-build are required. No actual VP9 playback, GPU copy on Switch, first guest draw, or successful nine-boot hardware result is claimed. The conservative queue retirement before a video update can still time out if a guest queue waits for future CPU signaling; that must be investigated if observed. AV1/H264, HDR, encrypted and alias image-pool paths remain unsupported. No private binaries, shader pack, or decompiled function bodies are published.
