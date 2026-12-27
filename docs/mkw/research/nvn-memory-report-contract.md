# MKW GPU address and report contract

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../final-status.md).

Baseline b985077fa8374d695a3ccfe5b35024e0bd6aba52; SDK identity as pinned in 917504. Reviewed the private SQLite catalog, exact selected pseudocode and indexed SDK globals. No proprietary instructions or source are distributed.

- SDK +0x641900 derives a buffer address from the pool's base and buffer offset; the backport must translate that entire buffer range into a valid Maxwell mapping. MAIN has 317 indexed references to BufferGetAddress outside bulk lookup. The existing whole-pool fast path omitted range validation, and the service path checked only the start. Addition could wrap in partial paths. All paths now use subtraction-based span validation; zero length still names one byte, as before. A virtual mapping failure propagates rather than returning its address or substituting the physical stand-in. The pre-existing fallback for physical allocation failure is not redesigned here.
- SDK +0x6a25d0 (24 MAIN references) and +0x6a2070 (66) record value/counter reports. The indexed global supplying ReportValue's report-semaphore control word has its structure-size bit clear, which is the four-word form. The NVIDIA MAXWELL_B class header documents this distinction (SET_REPORT_SEMAPHORE_D_STRUCTURE_SIZE); deko3d source/dk_variable.cpp explicitly requests FourWords and 16-byte alignment. The existing backport translated and logged just four bytes for ReportValue. It now uses 16 and validates alignment/40-bit address range for both reports; invalid records are logged and counted, not sent to the GPU. This check is not proof of physical page residency.
- SDK +0x68db00 records inline uniform updates in whole 32-bit words; the backport previously used an overflowable offset + length comparison and might read unaligned data before rejecting it at replay. Bounds and alignment now precede record allocation; zero-size updates produce no data record.

References (interface facts only, no copied implementation):
https://github.com/NVIDIA/open-gpu-doc/blob/master/classes/3d/clb197.h
https://github.com/devkitPro/deko3d/blob/master/source/dk_variable.cpp

Host regressions exercise the actual recorders, span boundaries and report validation. No real gameplay or performance result. Conditional rendering remains a separate task: SDK +0x6a2840 has modes 0 (equal) and 1 (not equal); Maxwell SET_RENDER_ENABLE_A/B/C has native predicate modes 3/4, but queue state, counter visibility and internal backend clears must be validated before enabling raw GPU methods.
