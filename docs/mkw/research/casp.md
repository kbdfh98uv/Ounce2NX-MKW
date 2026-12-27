# CASP: confirmed pre-entry CPU blocker — research, no runtime changes

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../final-status.md).

User-provided upstream last-summary.txt reports:
Boot failed: main: 6 instruction(s) the rewriter cannot translate; first 48607e80 at text+0x1289b8

The upstream issue URL/build ID was not supplied; public search did not locate it. The remaining five words and actual version are unknown. Do not assume the six are the same in 1.8.0.

## Reproduction

Fork HEAD 827ef06, src/runtime/rewrite.c Git blob e6e1664b48be951dde5981fa38671c21fd0bcc03 matches supplied Ounce2NX ZIP. Lines 130-133 recognize (word & 0xBFA07C00) == 0x08207C00; lines 201-203 return O2N_SITE_UNSUPPORTED. boot.c scans decompressed executable segment and fails on any unsupported encoding before entering guest. o2n_rewrite_apply also rejects it. Existing emit_cas only single-register 8/16/32/64-bit CAS, not CASP. Stub sizing for unsupported returns zero.
Host cc -O2 -Iinclude probe.c src/runtime/rewrite.c src/common/util.c -o probe; actual output:
word=48607e80 class=-2 unsupported=1 stub_words=0
valid even-pair encodings classified unsupported: 65536

Probe enumerated size bit 0/1, acquire 0/1, release 0/1, even Rs and Rt from 0 through 30, Rn from 0 through 31. This is a synthetic encoding count, not game site count. No actual game text read. Clang 17 assembled .inst 0x48607e80 with --target=aarch64-none-elf -march=armv8.1-a+lse; llvm-objdump -d --mattr=+lse confirmed caspa x0,x1,x0,x1,[x20]. Size bit 30=1; acquire bit 22=1; release bit 15=0; Rs=Rt=0, Rn=20. Same compare and desired pairs => memory value unchanged, returns atomic snapshot. Do not infer exact engine function without surrounding code.

## Supplied repositories

- mkw-recomp docs/project/research.md reports 6 CASP sites in initial research (205781 files, SDK 19.3.3, not verified 1.8.0). recomp/lifter.py casp packs two W values into uint64_t or two X values into __uint128_t, uses strong __atomic_compare_exchange_n with seq_cst and returns old pair. Checks even register starts and snapshots address before output. Good behavioral reference, not native stub. tools/cpu/lift_diff.py compares generated C to Unicorn; random CASP generator excludes overlap, SP, pair 30/31 and same compare/desired pair; extend tests rather than assume this covers reported opcode. No Unicorn installed here; not rerun.
- nxnative dm/tools/patch_nso.py casp_pair18 and site_casp, dm/tools/tests/test_x18_casp.py: remaps x18/x19 as pair for host ABI, preserves original CASP in output. It relies on host LSE; cannot run that instruction on Cortex-A57. Tests show useful register/pair invariants, not a lowering solution.
- Switch2RECOMP a64.py LDSTX and runtime/cpu.h swr_casp, runtime/cpu_helpers.c swr_cas128: uses x86 cmpxchg16b or host atomic helper. 128-bit mismatch returns two separate volatile loads; may tear. Non-CX16 fallback separately CASes low half and stores high half; unaligned x86 fallback also splits operation. Not safe as general native atomic implementation. AGPL/GPL license constraints; reference only.
- ounce-devkit README: packages libounce, OunceVK, libkaihen, uses devkitPro compiler unchanged. No A57 translation in supplied ZIP. No reason to replace toolchain.

## ARM and compiler evidence

- ARM CASP encoding/operation: https://www.scs.stanford.edu/~zyedidia/arm64/casp.html . Four orderings, 2x32-bit or 2x64-bit; compare pair receives prior memory even on mismatch. Rs/Rt starts must be even; Rn=31 is SP. Read both operands and address before writing results; W outputs zero-extend, XZR/WZR reads zero and discards writes. Natural alignment 8/16 bytes. Acquire/release per bits. A failed compare may write the original value back.
- ARM LDAXP: https://support.arm.com/documentation/ddi0596/2020-12/Base-Instructions/LDAXP--Load-Acquire-Exclusive-Pair-of-Registers- . Pre-v8.4 load of two 64-bit words can tear; successful STXP/STLXP of the pair validates read and gives atomic update. Do not exit mismatch path via CLREX alone. 2x32-bit pair already has 64-bit single-copy atomic read; same validated-write algorithm can cover both.
- LLVM D106039 https://reviews.llvm.org/D106039?id=360237 and follow-up https://lists.llvm.org/pipermail/llvm-commits/Week-of-Mon-20220207/1007552.html ; GCC PR111404 https://gcc.gnu.org/pipermail/gcc-cvs/2023-November/394322.html : both fixed incorrect 128-bit compare/exchange mismatch by storing loaded pair and retrying failed exclusive stores. ARM permits this write-back on mismatch. Do not use XZR as one of two load results merely because output is discarded; preserve full old pair for store-back.
- Local actual compiler experiment: clang 17 --target=aarch64-none-elf -mcpu=cortex-a57 -mno-outline-atomics -O2 -S on synthetic unsigned __int128 __atomic_compare_exchange_n, with acquire/acquire and relaxed/relaxed, generated LDAXP or LDXP followed by compare both halves, STXP of desired pair on match or original pair on mismatch; both paths CBNZ retry. No A57 execution here.

## Options, awaiting user decision

A. General native inline branch stub within existing rewriter: decode valid CASP as LSE, separate emitter, pair-exclusive loop, safe scratch allocation excludes both members of each operand pair and address, preserve SP/NZCV/LR and all non-output registers. Capture original SP if base=SP before effective address changes. Load old pair to distinct scratch registers. Compare both halves; select desired or loaded pair; complete exclusive store and retry if status nonzero; commit outputs only afterward. Use LDAXP for acquire, STLXP for release. Keep exclusive sequence short, no intervening memory accesses, calls, logging, TLS or allocation. Existing save_scratch helpers, branch reach and reserved patch words need review; reject odd Rs/Rt. No global lock. Optional fast path for Rs=Rt (no comparison; validated atomic load/store-back). This is preferred.
B. Minimal exact same-pair CASPA lowering: valid load/store-back with retry, but does not cover other CASP uses. Not recommended as sole fix.
C. Shared assembly helper or compiler-generated __atomic_compare_exchange_n: correct toolchains can lower to LL/SC, but guest register preservation, stack ABI/TLS, no libc fallback, alignment and branch reach need explicit control. More complex than local stub; no generic libatomic lock fallback.
D. Global software mutex/spinlock, two independent 64-bit CAS, LDP, LDAXP+CLREX alone, NOP, ignoring scan error: reject (not equivalent; may corrupt concurrent memory or fault).
E. Recompile all NSO or trap/emulate each instruction: unnecessary for known gap; added overhead.

## Acceptance before calling fixed

Host baseline reproduction (done). Future implementation tests: all 8 size/order forms, success/fail both halves, same pair (reported word), pair 30/31, base overlap with first/second operand, SP, preserved scratch + flags, alignment and invalid encodings; scan/stub size/branch reach. Compare synthetic instruction effects against LSE-capable Unicorn/QEMU and independent oracle; injected exclusive failures/tearing model, then real A57 multi-core contention and release/acquire tests. Emulator alone cannot prove weak memory ordering. Extend existing src/runtime/selftest.c, which currently tests scalar CAS/LDADD/LDAPR, not CASP. Report all unsupported offsets in local dump using executable segment only, distinguish unknown version. Validate cross-build, run selftest, then actual boot; no guarantee later graphics/memory blockers resolved. No new runtime code or hardware tests in this research.


## Implementation (approved)

Implemented in [76a7f12](https://github.com/kbdfh98uv/Ounce2NX-MK/commit/76a7f124299ffeafc5c5f2c840ce5323b29c2e21). Valid CASP W/X and relaxed/acquire/release/acq_rel classified as LSE; odd pair starts still unsupported. New pair-exclusive encoding helpers and emitter preserve existing scalar LSE paths. EOR/CBNZ comparison leaves NZCV untouched; scratch excludes both members of both pairs and address. Original SP reconstructed after saving scratch. On mismatch, write back loaded pair with exclusive store and retry on failure; same-pair optimized to one validated load/store loop. Outputs only updated after successful store, W zero-extends, XZR discarded. Retains existing 24-word reservation; reported opcode emits 10 words. Uses existing stack-based scratch convention (normal aligned guest stack, writable space below SP), no JIT or helper calls.

### Host verification actually run

```sh
python3 tests/cpu/test_casp.py
```

Linux host cc C11 -Wall -Wextra -Werror -O2: four unittest methods passed in 5.157 s. 65,536 valid encodings, 196,608 match/high mismatch/low mismatch scenarios with injected failed exclusive store; X pair model also injects a torn initial read. Additional no-retry cases, invalid odd pairs, insufficient stub capacity, out-of-range branch, scan and apply of reported word plus all eight forms, legacy scalar CAS/LDADD/LDAPR classification checks. Model checks decoded emitted instructions, expected memory/result registers, original SP, scratch preservation, width, acquire/release encodings, and absence of flag-changing instructions or other memory accesses inside exclusive sequence. Not an independent CPU emulator or actual weak-memory execution. Clang/LLVM A57 disassembly inspected for four representative stubs; reported word now classifies LSE, emits 10 words. Expanded console selftest blob (68 words) contains all eight CASP forms, scan found zero unsupported instructions; additional ten runtime assertions check results and memory, including zero-extension. Selftest was not executed here.

Published tree hashes match tested local source: rewrite.c f8fa5de9f82fe8764a9c27e5c86de6658191e5c6, rewrite.h 97edd2dc92b15151bb86b7dbeb28d56b9342427b, selftest.c 80d000ad43e29725eb80f9929786a04b15191599, test_casp.py ec94cacdf1cfccf447ce788fd05717473ad0fae0.

### Remaining validation

No devkitPro cross-build or real Switch A57 execution, multicore contention, architectural alignment-fault equivalence or actual MKW 1.8.0 text scan performed. Host tests validate the implementation against a synthetic state model, not hardware ordering. Existing stack scratch convention retained; no new handling of faults in stubs. Do not assert all six words in upstream report are CASP until local inventory supplies them. Rebuild runtime and run selftest, then inspect actual unsupported instruction census and first boot. No game data committed.
