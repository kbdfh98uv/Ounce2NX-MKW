# MKW 1.8.0 worker budget and ninth-boot fault

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../final-status.md).

This analysis applies to update 917504 and the full MAIN ID pinned in
[version.ini](../../../games/mario-kart-world/versions/917504/version.ini).
All offsets below are hexadecimal MAIN RVAs unless marked SDK. The owner’s
private NSOs, log, inventory, call graph, normal and isolated FDE exports
and pseudocode stay outside this repository.

## What changed on the console

| Observation | Eighth run | Ninth run |
| --- | --- | --- |
| Last blocker | CreateThread result `0x10801`, limit 96 | Data abort at `5d01c4`, thread 803 |
| Used / free | 3144 / 140 MiB | 447 / 2837 MiB |
| Logical initialization | Original six | Three at `ee1dbc` |
| GPU shared window in generated game.ini | Omitted | 256 KiB |

The eighth run recovered 46 MiB. The boost request succeeded but left
the limit at 96. The ninth stopped much earlier, after 21 successful guest
thread creations and 20 starts, with zero failed physical maps. The two RAM
samples measure different phases.

The comparison baseline is [9676e7a](https://github.com/kbdfh98uv/Ounce2NX-MKW/commit/9676e7a663791493af6e18040c271e8d36c0fc5e),
the last revision before the profile emission fix. Its exact deployment for
run eight is inferred. Against [97a182a](https://github.com/kbdfh98uv/Ounce2NX-MKW/commit/97a182a5d96a793976d787b690665e0f3e49e939)
the two generated profile differences were the core hook and pool setting.
Host checks also gained original-word validation. Downloaded Actions builds
[48820565501](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/48820565501)
and [48825628574](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/48825628574)
have byte-identical NSOs and NPDMs. The runtime ID is `bd83b2c61634b451`
and the NSO SHA-256 is `93963f9b77e0817012377ae75c31c7ea2ab68ddd14c5c3cae1babb0a854b94a2`.

The four observed guest pool sizes were `423000`, `5fa0000`, `601000` and
`100000` bytes in hex. Each exceeds the 64 KiB member limit. The 256 KiB
setting controls the window. The log shows no join, and the small self-test
blocks were outside the guest lazy heap. The real sharing code rejects all
four sizes in the host regression. The profile retains resident-only sharing.
Its savings and later lifetime behavior still need measurement.

## How the null got into the table

1. The init-array path `3470a40 → ee1d50 → ee1d70` stores six at `375e9b0`.
   The ninth veneer changed it to three before the reload at `ee1dc0`.
   This changed the derived masks from `3f/3e` to `07/06` and the capped
   count at `375e9b4` to three. The default `06` alone would have worked.
2. The manager at owner offset `1c0` is set up by `697dc0`. The default
   mask load at `697e88` is followed by a virtual call at `697e98`.
   The singleton allocated by `decf50` and initialized by `dee5c0` has
   vtable `35a0140`. Slot `148` at `35a0288` resolves to `2088040`.
   Its store at `2088050` replaces descriptor field `10` with **0x3e**.
   This selects cores 1 through 5 independently of the global count.
3. The call at `697ea4` enters `b30920`. At `b30c8c`, `b308d0` counts all
   five bits. The allocation at `b30cd0` calls `b312c0`, which clears each
   row's pointer pair at `b31314` with stride `88`. The transfer at `b30d14`
   publishes count and table at manager offsets `28` and `30`.
4. The fill loop reads the global at `b30db8` and `b30f88`. With three
   cores only bits 1 and 2 pass. The pointer store at `b30f1c` runs twice.
   Rows 2 through 4 retain their initialized nulls. The last two observed
   worker affinities were `02` and `04`.
5. The notification loop uses the allocated count. At `5d01c0` the third
   load takes the first field of row 2 from `[x8 + 0x110]`. The next load
   at `5d01c4` dereferences x0 to get the vtable. The recorded x21 was 2,
   x20 was `110`, x0 and FAR were zero, and LR `5d01d0` followed the previous
   virtual call. The missing object exists before the first notification.

The private replay runs the original initializer, virtual callback, allocation
and fill loops and consumer with mock allocators and OS services. Reapplying
the old veneer reproduces the same PC, LR, null, index and displacement.
Removing it gives five initialized rows and five notifications. No GPU path
participates in this reproduction.

## Reference audit

The union below includes direct references, GOT loads, overlapping function
entries and isolated FDE recoveries. An aligned pointer scan found one GOT
entry for each data word. A separate AArch64 page-reference scan found
additional reads missed in the normal listing, including `29b183c`.
Addresses denote containing functions unless indicated. Overlapping entries
are kept to make the audit reproducible.

| Data and GOT | Consumers and effect |
| --- | --- |
| Raw `375e9b0 / 36d3248` | `694a40`, `8a8d30/8a8f00`, `c873b0` size per-core storage. `dcaca0` reserves count × 512 KiB. |
| Same raw count | `9663a0`, `966830`, `b2fd80`, `b804e0`, `29b17f0` use core indices and masks. The last starts at index 4 and wraps through the count. `b30920` bounds the fill loop. `ee1d50/ee1d70` initialize and derive the other values. |
| Apparent raw data references | `dae914` and `dae920` in `dae810` are indexed previous-record accesses with a positive index. Their effective address starts at least 40 bytes later. |
| Capped `375e9b4 / 36d3c18` | `148a40`, `1506a0`, `17f000/17f200`, `2ec420`, `45c600`, `45dbc0`, `45dc90`, `45dd30`, `45e120`, `45e660`, `464220`, `46bbe0`, `472960`, `5e9fb0`, `69e1d0/69e1f0`, `71f770`, `cb2390`, `d6b6c0`, `de1740`, `de19e0` use the derived range for per-core state and iteration. |
| Same capped count | `8c680`, `28b8f40` generate dispatch masks. `b2df70`, `b2e570`, `b2f460`, `b2f8a0`, `dcb460`, `dcb790` size or traverse pools, participants and their auxiliary tables. The load at `b2e64c` reads the capped count. |
| All cores `37be948 / 36d8200` | `45dd30`, `45e660`, `6d4c80`, `8001c0`, `d6b5f0`, `d6b6c0`, `23d23c0` |
| Excluding zero `37be94c / 36d34b0` | `697dc0`, `afc1b0`, `2064e80`, `20657e0`, `2065a40`, `2065ca0`, `2065f50`, `296d380` |

This covers statically identified consumers in this image. Indirect runtime
aliases cannot be exhaustively excluded. All four global words, their
initializers, the TLS allocation and the separate `b2f460` pool are unchanged.

## Tenth profile

[Assembly](../../../games/mario-kart-world/versions/917504/asm/01-native-core-budget.s)
and [generated patch](../../../games/mario-kart-world/versions/917504/patches/01-native-core-budget.ini)
belong to the same runtime. The loader checks the full MAIN ID, original NPDM
core range, presence of all eleven hooks, cave coverage and original patch words.
It refuses the retired global hook and incomplete worker profiles.

- Only the three direct calls to `b2e570` at `dcb560`, `dcb704`, `dcd504`
  adapt an all-ones selection. The last call returns to the eighth abort
  chain at `dcd508`. Each uses a private stack copy of the descriptor.
  The engine still owns bit zero, popcount, capacity, priorities, stack
  sizes, worker construction, affinity, starts and destruction. With bit
  zero included, six workers become three. Otherwise five become two.
  That saves three real creation requests **per matching instance**.
  The number of simultaneously live instances and kernel peak remain unknown.
- Both regular dispatchers and the inline graph builder `8d520` (15 direct
  incoming branches) are covered after the two original TLS lookups and
  any current-core fallbacks. The adapter checks the complete worker table and
  folds selection bits 4/5 to 1/2 and 3 to 0 or 1. Before any worker wakes,
  it updates high pins in the materialized jobs, keeping a participating
  caller's pin, choosing a selected lane when necessary and leaving the
  unrestricted value `21` intact. This matters because `259c170` requires
  an exact participant. Task pointers, dependency edges and counts survive.
- Original code publishes the participant count and dense ordinal bitmap
  at pool offsets `114/118`. Both completion waits at `8c7d0` and `8e65c`
  still wait on the actual worker event at `200` signalled after work.
  Only the empty-mailbox wait at `8ec34` uses the SDK timed wait
  (2,097,152 ns). A wake or timeout rechecks the worker stop bit with
  acquire ordering. Only that bit takes the original exit at `8f83c`.
  Otherwise the original batch-stop check at `8ec38` runs. A timeout never
  sets a stop flag, sends a completion, or satisfies a join.
- The SDK reads core identity at `sdk+1708f0`, sets/gets affinity at
  `sdk+170900/170940` and queries available cores at `sdk+1709b0`.
  The gate preserves six guest lanes over the three physical application
  CPUs. It keys accepted affinities by TID, preserves kernel failures,
  rejects incompatible retained ideals, and falls back to physical
  observations for unknown or stale records. Start and creation success
  counters are separate from failures. Status and stop reports sample
  actual resource usage. No kernel limit is raised by this profile.

The [1.0.0 contribution](https://github.com/kbdfh98uv/Ounce2NX-MKW/pull/1)
suggested separating pool width and guest topology and inspecting lost
wakes. Offsets and behavior were established independently for 1.8.0.
The MIT [mkw-recomp kernel](https://github.com/adriadam10/mkw-recomp/tree/5675ef1598637ced4f81ca9067e44956a81991ea/runtime/core/kernel)
and upstream [gate](https://github.com/traumzip/Ounce2NX/blob/2f5624c509402592e2148f9c587c0a84596cd10a/src/runtime/gate.c)
were behavioral references. The gate keeps this project's nonblocking
game-thread rules.

## Caller migration during one batch

The original 917504 dispatchers sample the lane twice. The first sample
identifies the caller in the participant table. The second decides which
worker to exclude. Both caller loops take a third sample before setting
a worker stop bit and running the caller's tasks. A nonzero TLS value is
stable. A thread without that value can move CPUs between observations.
Run nine recorded a multi-core affinity, but it does not establish that
a dispatcher migrated. This is a separate risk from the ninth abort.

A local differential replay at `246c583` used a seven-task graph, the
`dcb560` constructor, both pool shapes and ordered pairs of distinct
logical lanes. It held the third observation equal to the second. The 24
stable controls passed. Of 60 forced changes, 43 failed a task or completion
check, including 35 that exhausted the scheduling bound. With a first
observation of zero and later observations of one, a pool without worker
zero could publish only lanes zero and two despite having a job pinned to
one. Fixing the exclusion alone still allowed the join to stop worker one
and overwrite the caller's identity. The original six-lane dispatcher also
samples independently. This test does not estimate incidence on hardware.

The version-specific fix keeps all three SDK queries. It uses the caller
lane published for that batch when choosing the replacement worker.

| MAIN RVA | Original word | Replacement | Purpose |
| --- | --- | --- | --- |
| `8c8c0`, `8db68`, `281bea0` | `b9411276` | `BL cave+188` | Keep exclusion consistent with the caller, then load the projected selection |
| `8c74c` | `b980028a` | `BL cave+194` | Preserve the inline caller before scanning stop targets |
| `8e520` | `b980026a` | `BL cave+19c` | Preserve the ordinary caller before scanning stop targets |

Offsets and branch targets come from the original private MAIN, its
decompilation and the [generated plan](../../../games/mario-kart-world/versions/917504/patches/01-native-core-budget.ini).
The branch encoder computes the final instruction from the installed cave
address. Both join adapters replay the signed count load. They keep the
sample for other pool shapes, invalid identities, an empty or unprojected
selection, and any batch without the caller context in its first slot.
The code leaves the TLS slot, CPU mask policy, callback loop, event signals
and completion waits under their existing owners. The two join sites follow
the original caller participation check. A scan of direct branches to
`8e780` found the two caller sites and the unchanged worker entry.

## Pending jobs when lanes share a worker

The 917504 worker context contains a mailbox at `+08`, an array pointer
at `+18`, and capacity, head and occupancy at `+20/24/28`. Both the locked
delivery in `259c170` and its inline counterpart in `8e780` omit the write
when the ring is full. The helper still reports delivery. Reducing the
worker count can send three otherwise separate streams to one destination.
The tenth candidate at `51f9a8c` therefore has a reproducible loss of work
under pressure. This is separate from the ninth boot's null pointer.

In the table below the caller uses lane zero. The cooperative scheduler
lets it distribute the ready graph before the other participants drain
their mailboxes. The baseline uses the original constructor and six
participant lanes. The same bounded idle check applies to both sides.

| Source pins and repetitions | Original callbacks | Reduced at `51f9a8c` | Current callbacks |
| --- | ---: | ---: | ---: |
| 1, 3, 4 repeated five times without worker 0 | 15 | 9 | 15 |
| 1, 4 repeated eight times with worker 0 | 16 | 9 | 16 |
| 1, 3, 4 repeated nine times without worker 0 | 27 | 9 | 27 |
| 2, 5 repeated six times with worker 0 | 12 | 9 | 12 |

The original per-lane capacity is nine pending deliveries including the
mailbox. Six such destinations hold 54 in aggregate. Revision `427067f`
provided 64 queued entries per destination and passed the 54 and 64 job
cases. A larger single-destination burst still lost work.

## Queue capacity from the owner's batch

The new regression uses the 1.8.0 constructor at `dcb790`, a synthetic
graph with one execution per node and a suspended consumer. Lane zero
distributes the entire burst to a worker on lane two via projected lane
five. On the [previous Actions package](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/49620224238)
each of the three constructors completed 65 of 65 jobs. At both 66 and
127 jobs only 65 callbacks ran, and the completion checks timed out in
the bounded scheduler. The mailbox and 64 ring entries had filled. The
first 65 callbacks were in order. This demonstrates a failure mechanism
under scripted load. It does not establish the size of a console burst.

The matching private MAIN, call index and pseudocode show that each
pool owner has already published a batch pointer in the object in X19.
The batch constructor reads an unsigned 16-bit job capacity at `dcb850`
and stores the capacity at batch offset zero at `dcb8a8` on successful
allocation. The replay checks all direct calls, executes the real
constructor on the test descriptor and executes the corresponding
store to the owner. It then enters the patched pool call with that owner.
All RVAs below are for the pinned update 917504 only.

| Pool call | Original word | Replacement | Batch call | Owner store | Owner field |
| --- | --- | --- | --- | --- | --- |
| `dcb560` | `97f58c04` | `BL cave+100` | `dcb510` | `dcb51c` | `+08` |
| `dcb704` | `97f58b9b` | `BL cave+108` | `dcb69c` | `dcb6a4` | `+c8` |
| `dcd504` | `97f5841b` | `BL cave+110` | `dcd1f0` | `dcd1f8` | `+4c8` |

Only default requests already selected for reduction read this field.
The 80-byte stack frame contains a 48-byte descriptor copy and a separate
width. An absent batch, zero capacity or a value outside the u16 range
keeps the previous 64-slot minimum. The engine retains its original
allocation failure path. This guard cannot make an invalid batch usable.

For a batch capacity N and W real workers the table holds W pointers
followed by W + 1 independent rings of max(64, N) pointers each. This
costs eight bytes per entry. A worker binds its ring only if the caller
base follows the exact live table, W is two or three, the insertion
index is in range and the width is valid. The mailbox is separate.
This keeps allocation off the dispatch path and preserves the original
mutex, enqueue, wake and release operations. No new polling loop runs.

| Example capacity | Workers | Ring storage | Increase over `427067f` |
| ---: | ---: | ---: | ---: |
| 4,800 | 3 | 150 KiB | 148 KiB |
| 1,536 | 3 | 48 KiB | 46 KiB |
| 1,536 | 2 | 36 KiB | 34.5 KiB |

These sizes follow the initial values in `dcae30` / `dcaf50` (150 × 32),
the configurable setup before `b97540` and the secondary descriptor at
`dcd1b0`. The general setup has a configuration callback. Actual capacities
and concurrent pool counts can vary. One instance of each example adds
228.5 KiB over the previous plan, before allocator rounding. At the u16
limit, four rings would require 2,097,120 bytes. A custom heap could run
out before the process reaches its RAM limit. The bound covers up to one
pending delivery per paired job to the same destination. Larger foreign
batches or extra simultaneous enqueues outside that bound remain unproven.

The dispatch loop advances the pointer with the pin load and only writes
a redirected pin. The [public ARM64 test](../../../tests/profile/test_mkw_workers.py)
counts from the inline hook through its return for a fixed 512-job mix.
The count dropped from 5,200 to 4,689 instructions. With 512 low or
unrestricted pins it dropped from 3,664 to 3,153 and with only high pins
from 7,760 to 7,249. These are instruction counts in Unicorn. Cortex-A57
cycles, memory stalls, wall time and frame rate remain unmeasured.

| MAIN RVA | Original word | Replacement | Purpose |
| --- | --- | --- | --- |
| `8ec34` | `94ac8563` | `BL cave+318` | Recheck the stop flag after an empty mailbox wait |
| `b2e6d0` | `97e30938` | `BL cave+340` | Extend the original table allocation and assign the caller's ring |
| `b2e928` | `a90f2349` | `BL cave+3b0` | Assign the next worker ring before starting its worker |

The original MAIN prologue and decompilation establish the constructor
frame, private descriptor address, allocation argument and ordinal.
Only a matching private copy with mask seven and a count of two or three
requests the extra storage. The array starts at its original base.
A null allocator return passes through without installing a ring. The
allocation still has to succeed. Worker initialization checks the caller
capacity and index before replacing the embedded pointer and capacity.
Both delivery paths and their original mutex, event and dependency logic
remain intact. The adapter never reports a task complete.

The pool destructor at `281bd70` invokes worker shutdown and deletion
before the table release at `1a3990`. The latter frees the base via
`1a3a30` and clears the table. The private test executes those two routines
and intercepts worker shutdown, object deletion, heap release and SDK
cleanup. It checks the call order and a single release of the original
base. Separate tests fill every ring starting at position 61, verify
the wrapped entries and check guard bytes on both sides of the allocation.

Use the matching runtime and game.ini together. This revision has 19
patches and 195 cave words. Earlier worker plans are incompatible.

## Reproduction and limits

Run from the checkout with devkitA64 and the Python dependencies in Actions.
The last two commands take a private ExeFS and do not need RomFS or keys.
Use an extracted MKW Actions bundle from the exact checkout for the final command.

~~~sh
make check-public check-cave
python3 -m unittest discover -s tests/profile -p 'test_*.py' -v
python3 -I scripts/mkw_exefs_audit.py /path/to/exefs --profile games/mario-kart-world
python3 -I tests/profile/verify_mkw_workers.py /path/to/exefs --bundle /path/to/extracted-runtime --stress
~~~

The optional `--bundle` checks the six manifest files, runtime segments,
compiler ID, commit and game.ini before loading any private modules.
Without it the replay uses the reviewed reference profile. The host
[loader](../../../tests/profile/worker_loader.c) reads the INI, encodes
branches and applies the patches with the production C routines. A second
encoder checks all worker branches and cave words. Unicorn runs the C
loader output at test addresses. It does not boot Horizon or the full NSO.

The local check verified five IDs, 15 segment hashes, 19 original patch
words and the Switch 2 NPDM. The C rewriter scanned and applied to 14,412,728
aligned words across the five modules. The private Unicorn harness tested
the ninth failure and corrected path, both constructor shapes at all three
calls before and after the change, six pinned jobs and an unrestricted job,
real mailbox delivery, 1,536 mask cases and 288 caller cases. It invokes the worker
callback explicitly for the split preparation path.

A second pass runs the original `8e780` worker loop on two to six cooperative
Unicorn contexts. It covers six scheduling orders and a graph with four
dependency edges. The test requires exactly one callback for each of seven
tasks, all predecessors before their dependents, a matching lane for each
fixed destination, and one actual worker signal per completion wait. A wait
without that signal stays blocked. SDK calls, OS scheduling, allocation
and task bodies are mocked. These checks cannot exclude hardware timing
races, prove the full title fits 96 live threads or certify a guest frame.

The optional stress run covers the following cases with the same SDK mocks.

| Coverage | Schedules | Task callbacks | Worker completions |
| --- | ---: | ---: | ---: |
| Ten directed acyclic graphs, three constructor sites, both pool shapes, six orders | 360 | 2,520 | 720 |
| Six stable TLS lanes and all 216 triples without TLS, both pool shapes and both join paths | 888 | 6,216 | 1,850 |
| 36 consecutive batches per constructor and shape, alternating dependencies and caller locations | 216 | 1,512 | 450 |
| Four concentrated loads at each constructor, original and reduced, with teardown | 24 | 420 | 84 |
| Variable graphs of 2 to 28 jobs with changing scheduling order and delayed participants | 216 | 2,880 | 450 |
| 54 or 64 jobs with the same destination, three caller identities, all constructors and both shapes | 36 | 2,124 | 72 |
| Full batches of 65, 66, 127, 1,536 and 4,800 jobs, wrapped final ring and teardown | 21 | 9,420 | 42 |
| Native batch, 66 unrestricted jobs with dependencies, two, three and eight executions per job, original and reduced | 18 | 5,148 | 63 |
| Total | 1,779 | 30,240 | 3,731 |

The triples include synthetic combinations beyond what a single fixed
affinity mask allows. The harness checks the observed SDK call sequence,
participant identities before and after the join, callback order and
matching completion events. It uses synthetic task bodies and cooperative
scheduling. It cannot measure simultaneous physical threads or GPU output.

The [MKW build](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/49149570499)
and [Switch build](https://github.com/kbdfh98uv/Ounce2NX-MKW/actions/runs/49149580874)
at `b410f96` produced identical decompressed ARM64 text and data. The
read-only sections differ by the 20-byte build ID and one byte in the
embedded self-test fragment shader. Use the MKW workflow artifact as a
unit. Its self-test shader matches the bytes in both comparison builds,
and its ZIP includes the matching reference game.ini, commit and hashes.

The next physical evidence is a log with the matching runtime and profile,
the kernel thread sample past `dcd504`, and an actual guest draw and copied
NVN present with visible output. The launcher and graphics self-test can
already increment the frame count. See the [staging procedure](../../../games/mario-kart-world/README.md).
