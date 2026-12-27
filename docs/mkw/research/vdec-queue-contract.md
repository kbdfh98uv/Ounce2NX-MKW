# MKW 1.8.0 VP9 buffer and event contract audit

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../final-status.md).

Baseline c9f454c7632f2b20eb6fb750d5c36c013ab8f2a2. Matching private SDK and subsdk0 identities in profile 917504.
Reviewed indexed pseudocode and direct calls, not a physical execution trace.

- SDK +0x32fb00: registration checks the existing registration flag and a bounded eight-entry acquisition queue. SDK +0x32ff40 returns a result and yields the index plus 16-byte native handle; empty queue returns 0x1c286f.
- SDK +0x32ff90: release is a void SDK API with a native pre-sync argument and a bounded queue; its error path aborts. SubSDK0 +0x4770 passes the frame's pre-sync, reacquires, stores its post-sync and arms the event. SubSDK0 +0x102e0 uses the void RequestSyncPointEvent and links the waiter.
- SDK +0x46e960 and +0x5ca560 delegate to the actual sync-point implementation. A caller at MAIN +0x2996af0 also uses the native readiness result for a triple-buffer rotation. The video wrapper therefore must not pretend a foreign fence is reached.

The core now refuses a full registration/release before changing buffer state, rejects duplicate registration and repeated release without acquisition, and rejects zero/invalid/future generations. VP9 void register/release wrappers stop explicitly on rejected operations. The event hook uses the void signature and does not signal on foreign handles or event-table exhaustion. TryWait returns false for foreign handles; the void wait stops explicitly rather than reporting completion. All-zero handles retain the existing no-fence convention (the player initializes all 16 bytes to zero). Retired decoder cancellation retains the previous behavior.

Still open: release pre-sync is not yet integrated with GPU ownership; foreign native fence translation and retired-generation semantics need additional evidence. No claims about decoding throughput, actual playback, or gameplay. The host core test covers overflow without mutation, duplicate ownership, generation and correct pending order. SDK instructions were not available for all these functions; no guest instructions are patched.
