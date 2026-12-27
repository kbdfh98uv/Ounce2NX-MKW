# Window texture ownership

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../final-status.md).

The NVN window path copies the game's texture to a separate Deko3D swapchain image. The native display acquire fence protects the swapchain image. The game needs a second dependency that protects its source texture until the copy and any diagnostic reads finish. Previously, a later NVN acquire reported immediate availability even if presentation was queued on the service thread or the copy was still in flight. A producer on another GPU queue could then overwrite that source.

Acquire now runs through the same mailbox as presentation. An image that has never been copied is immediately available. After a present, acquire copies the image's submitted release fence into the supplied NVN sync. Without a sync it waits in short slices and retains ownership on timeout. The release follows the blit or upscale, probe reads, and a full GPU barrier. The window tracks the guest's acquired indices and texture generations. The stall overlay only rereads the last image while the guest does not own it. If the source or queue is invalid, the present fails and does not increment the game present count.

Deko3D reference `373bfd43d8b2d805fa2eb7d406dbb823032df958`, [acquire and present](https://github.com/devkitPro/deko3d/blob/373bfd43d8b2d805fa2eb7d406dbb823032df958/source/dk_swapchain.cpp), [queue fence implementation](https://github.com/devkitPro/deko3d/blob/373bfd43d8b2d805fa2eb7d406dbb823032df958/source/dk_queue.cpp), [full barrier](https://github.com/devkitPro/deko3d/blob/373bfd43d8b2d805fa2eb7d406dbb823032df958/source/maxwell/gpu_base.cpp). Follow-up hardware gate in the next MKW boot: verify a new guest frame and check repeated texture acquisition and the source/copy probe on Switch V1.
