# Fixed-refresh SDR VI capability compatibility

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../final-status.md).

Reviewed the private 1.8.0 MAIN import/PLT index and SDK pseudocode. The runtime's OpenDefaultDisplay returns its own opaque object, not the SDK DefaultDisplay singleton. Unhooked public queries reject that object with 0x272; their internal paths require Switch 2 mode/HDR events. MAIN +0x25a8710 checks the VRR query result and capability, and can call ClearLayerExtendedSwapInterval when VRR is unavailable. MAIN +0x69cbb0 and +0x25a88c0 consume HDR outputs even when the result is ignored.

- SDK +0x5d5f10 / detail +0x5d3730: bool capability output. Report fixed refresh (false) on our valid display.
- SDK +0x5d5d90 / detail +0x5d3380: bool HDR status, 32-bit format, 16-bit luminance. Report SDR (format 0), inactive HDR and absent HDR luminance (0). This describes the backport's real output, not HDR emulation.
- SDK +0x5d5dd0 / detail +0x5d34b0: 16-bit HDR paper white, 0x272 on unavailable event. No HDR paper white is available; return 0x272 and initialize the valid output to zero rather than leaving MAIN's stack uninitialized.
- SDK +0x5d5940: void clear of the extended swap interval. No extended interval exists in the runtime; preserve existing pacing.

Host tests extract the actual functions and verify output widths, wrong-display rejection and null arguments. These hooks make no GPU or IPC request, allocate no memory, and change no timing. Still open: GetDisplayVsyncEvent is directly called in MAIN graphics initialization (+0xdd07a0) and requires a real V1 display event with the guest SDK's ownership ABI. Additional HDR metadata setters are not qualified. No proprietary code or original instructions distributed. No console verification of these changes.
