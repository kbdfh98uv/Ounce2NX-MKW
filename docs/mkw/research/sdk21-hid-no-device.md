# SDK 21 HID no-device coverage

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../final-status.md).

Matching private 1.8.0 catalog: queried MAIN's dynamic symbols, PLT and direct call index for Jcms/Nmouse. Four previously unhooked public APIs were found:

- GetJcmsStates (SDK +0x6df440, detail +0x6dc220): count return, 32-byte sample stride. MAIN +0x402400 and +0x293baf0 request 16 samples and read the sampling number of element zero even when the count return is not used. The no-device path now returns zero and initializes just that first sample to the disconnected state, only if the caller supplies positive capacity and storage. This is an offline compatibility representation, not an original SDK trace.
- StopJcms (+0x6df3e0, detail +0x6dc110): void setter with fatal result path; MAIN +0x2590aa0 calls it during controller changes. The absent sensor has nothing to stop. Ordinary Npad and six-axis paths are unchanged.
- EnableNmousePointer (+0x6df7d0) and SetNmousePointerPosition (+0x6df7f0): public bool wrappers map detail result zero to true. Detail handle validation (+0x6dd6a0) returns a nonzero result for unavailable handles. MAIN +0x29406f0/+0x2940710 guard on a positive mouse count; preserve false when no pointer exists. No HID command is issued.

New hooks use the previously qualified SDK identity gate. The existing veneer index ABI is unchanged; only the maximum capacity of the boot-time hook array increases (16 bools and 16 reserved veneer slots, no gameplay allocations). The host regression checks first-sample bounds and canaries, zero/negative capacity, start/stop, and false pointer results. The exact indexed MAIN Jcms/Nmouse direct import subset is covered; this does not certify hardware controller behavior, indirect callers, or the rest of the SDK. No proprietary code distributed.
