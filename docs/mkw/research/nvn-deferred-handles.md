# NVN2 deferred handle arrays on Switch V1

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../final-status.md).

## Evidence from the owner's 1.8.0 dump

MAIN's resolver at `0xdd0da0` stores the deferred texture function in slot
`0x3779ee8` via GOT `0x36e0e18`. The wrapper at `0x2605520` takes a base,
an index in eight-byte units and a packed stage selector. Its non-inlined
path uses the slot and passes a single handle by address. The native inline
path emits a control record instead. The Ghidra index contains eight direct
calls from four functions, including two at `0x45940` and `0x4598c`. These
are static call sites. Which ones run before the first present is unknown.

The 917504 SDK stores a pointer in a 16-byte control record. Its queue
submitter at `0x66d240` enters the decoder at `0x66c860`. The decoder
reads the array during submission. The SDK's list-copy path preserves the
pointer. The four record families share the same timing.

| Resource | SDK recorder RVA | Type | Graphics bank 2 base | Slots |
| --- | --- | --- | --- | --- |
| Combined texture and sampler | `687c30` | `17` | `0x020` | 32 |
| Image | `688b30` | `1c` | `0x120` | 8 |
| Separate texture | `686270` | `18` | `0x168` | 128 |
| Separate sampler | `687170` | `19` | `0x568` | 128 |

The first row has identified non-resolver references in MAIN. The other
three are covered by the same implementation and the original SDK replay.
The private test supplies the two values of the SDK's inline selector and
checks both encodings. It does not turn native inlining on in the runtime.
The compatibility layer records through the hooked API. It does not
interpret arbitrary native command streams.

## Lifetime and replay

The previous runtime discarded conventional deferred handles, including
fragment texture binds. Keep the guest CPU address during recording and
through called and copied lists. Capture the Maxwell handle words for each
queued submit in list order using the existing 1,024-word allocation.
The service consumes the frozen words without reading the guest array.
When a submit does not fit, fall back to synchronous replay of the whole
batch. Check every deferred span before emitting work. Invalid spans and
unmatched snapshot records fail the submission.

Immediate and deferred replay update the same four tables and their bank
2 dirty intervals. Task and mesh resources retain separate state and
revision counters. No mesh shader execution is enabled by this change.
The [earlier binding review](shaders/mesh-binding-completion.md) records
the independent implementations consulted. Deferred buffers and deferred
push constants remain separate, unsupported operations.

## Tests

Run the local-only probe with Unicorn 2.1.4 and the shader dependencies.

~~~sh
python3 -I tests/profile/verify_mkw_deferred.py /path/to/exefs
O2N_DEKO_INCLUDE="$DEVKITPRO/libnx/include" python3 tests/profile/test_mkw_deferred.py
~~~

After the five ID and 15 segment checks, the probe runs the original MAIN
wrapper, all four SDK recorders and the SDK queue submitter with synthetic
inputs. Both MAIN paths produced vertex slot 3 and fragment slot 7 from
array index 2. Two submissions with different contents for each route and
each one-element and full-range SDK encoding yielded the expected bank
updates in all 20 output streams. The output is command data in host RAM.

The C fixture compiles the runtime's recorder, queue types, snapshot,
preflight and replay helpers. It checks repeated submissions, changing
source storage, zero unbind, mixed stages, calls, copies, mismatched tags,
invalid spans and the synchronous path for 1,032 words. It does not
establish a console image or a successful hardware submit.
