# NVN command recording failure contract

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../final-status.md).

Private 1.8.0 SDK pseudocode, matching profile 917504: AddCommandMemory (+0x6431c0), AddControlMemory (+0x6433b0), BeginRecording (+0x643530), EndRecording (+0x6435f0), CallCommands (+0x644b40), CopyCommands (+0x644ba0). The original recorder reports exhausted memory through a callback and explicitly aborts when the callback cannot supply enough. EndRecording returns 0 if not recording. The previous backport could increment drops but still hand the game a handle missing commands. This is not valid GPU work.

The portable recorder now marks an invalid recording in its existing recording word, preserving the guest structure size/offsets. It refuses a partial handle, validates encoded addresses and spans, preserves the active state while asking for the terminal control entry, rejects malformed/recursive self links and a failed Call/Copy poisons the destination. The game-facing void API logs failures; EndRecording returns 0 for invalid recording rather than pretending success (not the original SDK fatal diagnostic). A fresh recording can recover. No additional allocations or normal-path command-list pre-scan; no added GPU waits. Callback recursion is bounded. The walker cannot establish arbitrary guest address residency; malformed but representable pointers and multi-node cycles still require mapped-memory validation or the existing step limit.

Host regression exercises successful callbacks/linked lists and failure cases using the real C recorder. No guest bytes are redistributed. Physical behavior and performance remain untested.
