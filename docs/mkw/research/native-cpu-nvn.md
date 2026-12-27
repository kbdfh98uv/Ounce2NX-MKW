# Native CPU-only NVN2 matrix helpers — MKW 1.8.0

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../final-status.md).

Private exact-build audit identifies SDK+0x656ea0 (280 bytes) as the matrix storage-size calculation and SDK+0x6563e0 (1964 bytes) as the CPU matrix converter. The first device argument is unused in both pseudocode bodies. The size routine reads a format table and has no calls. The converter directly calls two internal CPU arithmetic/format helpers (SDK+0x65c630 and +0x65c790) and guest memcpy/memset PLT entries; the helper bodies have no further calls. No GPU service, command queue, device-object dereference, or indirect call is present in the recorded functions. Their pointers are returned directly to the guest so execution uses its original ABI, TLS and relocated code, not a host call on the GPU service thread.

The fallback is limited to two exact names, full 32-byte SDK Build ID 7a68b13d88183767fb9c7babffe89f3d368752e2000000000000000000000000, and exact text extent (offset 0, 8650544 bytes). Boot registers the mapping after loading, rewriting and protecting the modules. Other SDK versions retain the existing missing-function path. No original source or NSO is redistributed.

This provides the original CPU matrix data layout and conversion, not an Ampere tensor core on Maxwell. Command-buffer conversion, shader cooperative-vector operations and downstream use of such layouts still require implementation and physical validation. Host tests verify whitelist/identity/extent only; actual numerical execution on Cortex-A57 remains to be measured.
