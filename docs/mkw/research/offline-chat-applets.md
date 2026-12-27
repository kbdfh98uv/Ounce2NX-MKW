# Offline GameChat applet fallback

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../final-status.md).

The exact MAIN direct-import call census has 26 distinct nn::chat symbols. The last three are dispatched from MAIN +0x2930140. SDK +0x6bec20 conditionally enters the chat-start applet; SDK +0x6bee40 tail wrapper delegates to +0x6bed60, which conditionally enters the camera configuration applet. Their helpers +0x6c0270 and +0x6c0400 return 0x32e2 when the request is not accepted. MAIN stores the result and +0x29301e0 explicitly distinguishes nonzero from success. Use that result offline, without opening an unavailable applet or retaining account data. SDK +0x6becd0 has a void API and only shows a guide when the service requests it; offline it logs once and returns without opening an applet.

All three hooks are guarded by the previously verified SDK identity. The host regression exercises the cancellation result and confirms no active room is created. The 26 directly referenced chat imports now have offline handlers; this does not establish coverage of indirect calls, full SDK compatibility or physical boot. No applets are emulated. The original SDK and game code are not distributed.
