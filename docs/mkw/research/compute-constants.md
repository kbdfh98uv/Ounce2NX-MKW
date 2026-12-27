# Compute constants on Switch V1

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../final-status.md).

The matching 917504 MAIN contains calls to the direct dispatch slot at
`0xa197c` and to the indirect slot at `0x27988c`, among others. The latter
passes an address displaced by four bytes. The SDK's recorders at
`0x691130` and `0x6912f0` retain three 32-bit counts or a 64-bit address.
The private [probe](../../../tests/profile/verify_mkw_deferred.py) executes
both with synthetic inputs. It leaves the indirect address unmapped on the
CPU. The probe also verifies immediate copies for graphics and compute
push constants, including the 16 and 32 bytes used by MAIN at `0x1840694`
and `0x1841110`. None of these static sites establishes execution on boot.

## Two failures reproduced before the change

The old 2 MiB compute ring and the most recent grid belonged to the entire
backend. A small host harness compiled the actual constant functions at
`009c03d` with deko3d memory and command calls mocked.

1. Queue A bound grid (1,2,3), B bound (5,6,7) and A requested (5,6,7).
   The global comparison skipped A's rebind. Its address still held (1,2,3).
2. After 1,637 allocations of 1,280 bytes the next indirect job reserved
   its bank 0 at the end of the ring. Allocating the 2,560-byte handle
   table for bank 2 wrapped the ring and cleared the bank 0 address.
   The GPU count copy was omitted, the grid remained `0xffffffff` and
   the first bank was overwritten without waiting for its last reader.

These are host reproductions. There is no claim that either one caused
the ninth boot's CPU exception.

## Ownership and ordering

Each ordinary queue now keeps its own grid, storage buffer rows, texture
and image handles and push constants. Its existing driver memory block
also contains compute banks 0 and 2. Missing driver memory refuses queue
creation. Graphics keeps its pipelined constant updates. Compute writes
use inline DMA in the command list, with full barriers before and after
and shader invalidation on the consumer side. Indirect jobs always copy
the three counts on the GPU into the current queue's bank. The next
direct dispatch restores its explicit grid.

A high-scratch dispatch captures the banks its shader reads in its own
command slice. The existing slice fence guards reuse. This path leaves
the game queue's dirty intervals and cached dimensions intact.

| Requested GPU memory, rounded to 4 KiB | Previous | Current |
| --- | ---: | ---: |
| Shared ring | 2,048 KiB | 0 |
| Driver banks per game queue | 28 KiB | 32 KiB |
| Driver banks per auxiliary queue, 16 slices | 32 KiB | 92 KiB |

At the maximum of eight game queues and both auxiliary queues, these
allocations total 440 KiB instead of 2,336 KiB. The 1,896 KiB difference
covers these blocks only. It excludes CPU queue metadata, allocator
overhead and commands in flight. Kernel RAM use, GPU throughput and the
cost of the extra barriers remain unmeasured on Switch V1.

## Regression

~~~sh
O2N_DEKO_INCLUDE="$DEVKITPRO/libnx/include" python3 tests/profile/test_mkw_compute_banks.py
python3 -I tests/profile/verify_mkw_deferred.py /path/to/exefs
~~~

The [fixture](../../../tests/profile/compute_banks.c) compiles the real
queue types and replay helpers against the deko3d API. A delayed command
recorder checks the two-queue transition, 2,048 changing grids, repeated
indirect copies whose source changes before retirement, direct restoration,
auxiliary snapshots, storage limits, the highest bank 2 row and graphics
isolation. The mock enforces the requested ordering. It cannot verify the
physical GPU's cache behavior.
