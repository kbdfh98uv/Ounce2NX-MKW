# Offline GameChat follow-up (MKW 1.8.0)

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../final-status.md).

Identity: matching SDK and MAIN in profile 917504. Private SQLite PLT and direct-call index plus selected decompiler results were reviewed. No guest code or assembly is included; no original words are patched.

## Screen sharing

MAIN has two direct calls at RVAs 0x635688 and 0x6356b4 in the same function, passing enum values 0 and 1. Unlike the initial room query, these calls are controlled by capture restrictions, not IsChatting. The caller independently changes screenshots and recording through nn::oe. The SDK export at RVA 0x6bbfc0 is a void setter which changes RTC video/audio capture and calls the chat user service, aborting on error. Our offline Initialize does not create that service. A symbol hook now handles both observed modes as no RTC capture exists in the offline implementation. It leaves the caller's screenshot/recording calls intact and logs unexpected values once. No room/session is created.

## Room queries

The initial room query at MAIN 0xd32268 is guarded by IsChatting. The per-update path at 0x36ab50 uses the previous and current state to enter room initialization/teardown and does not enter the active-room update if false. Other queries in teardown and UI helpers have different guards; there are 16 direct sites in total. Do not claim all are unreachable or zero-fill the opaque RoomInfo without a verified no-room result and layout.

## Camera memory and video

The indexed CreateNativeMemory call at MAIN 0x1c6bc98 is in a USB camera output-buffer pool path, not a general NVN allocator. The existing offline camera correction should prevent that unsupported route; no fabricated memory handle is added. TryWaitNativeSync is already hooked by vdec.c when its decoder hooks are installed. Foreign sync handles currently count as reached, and decoder release ignores its input sync; these need ownership and completion evidence before changing them or claiming synchronized playback. The camera path and VP9 path must be considered separately.

Host tests check offline modes without a real service. Physical certification remains pending. Boot logging now reports the new FP16 rewrite class per module.
