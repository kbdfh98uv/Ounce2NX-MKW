# Native worker budget — MKW 1.8.0 (917504)

The seventh and eighth hardware runs stopped at CreateThread result 0x10801 (application thread limit 96). The eighth run requested the pm:shell boost successfully, but the actual limit remained 96. Returning fabricated handles, suppressing the abort, or silently dropping workers would not preserve job execution.

## Static analysis

Reviewed the owner's private function database, pseudocode, exports and reports for MAIN build ID d00e4f399e411d0613aa8d26b1c02fef00000000000000000000000000000000. No original game files or decompiled function bodies are included here.

- Init-array entry at MAIN+0x3470a40 leads to MAIN+0xee1d50, then MAIN+0xee1d70.
- The engine initializes the logical core count at MAIN+0x375e9b0 to six. Its subsequent masks and capped worker count use that value (the latter at MAIN+0x375e9b4).
- MAIN+0xb2e570 constructs a mask, counts selected bits, sizes the worker array, and creates one worker per selected bit. Its direct callers include MAIN+0xdcb560, +0xdcb704, +0xdcd504. The last matches the abort chain's return address +0xdcd508.
- Other consumers include MAIN+0xb30920 and the relocated reference used by MAIN+0xb2f460. Adjusting the common initialization is preferable to bypassing individual thread-creation calls.

## Adaptation

Intercept the call at MAIN+0xee1dbc, identified as a direct BL to MAIN+0x2baf700 (AllocateTlsSlot PLT). A six-instruction AArch64 veneer uses the original return address to locate the writable count, stores three, and tail-branches to the original target. It preserves argument registers, LR, SP and flags; only caller-saved x9/x10 are used. The count is reloaded after this call, before mask derivation. No tasks or synchronization objects are deliberately skipped. Source and generated profile words are in the version-specific asm and patches directories.

The expected original BL word is derived from the exact call site and target in the private analysis, not a raw instruction dump. Deep local preflight must compare it against the decompressed original NSO, along with the other original patch words; the runtime's own checks remain in place.

## Validation scope

Host tests check encoding, address arithmetic, preserved original branch target, worker-mask arithmetic, generated game.ini and original-word verification on synthetic NSOs. This is not proof of guest execution. Actual thread counts, available memory, worker completion and any fixed-six-core assumptions must still be checked in execution. Do not certify a rendered frame from these tests.

The resident small-pool feature is now propagated into game.ini, but its physical savings remain unmeasured. The full-heap memory packing experiments in the supplied forks report stale-data risks; they must not be imported blindly. The eighth run already confirmed the separate zero-page reclaim fix (46 MiB recovered).
