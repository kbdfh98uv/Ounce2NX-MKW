# Native execution and Horizon compatibility

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../../final-status.md).

## Host preparation and installed entry

Sources: README.md, docs/usage.md, docs/profile.md, scripts/pack-game.py, scripts/o2n_profile.py, tools/host/o2n_nup.py, scripts/sdftp.py, src/game/main.c, config/game.npdm.json.

The desktop GUI and command-line tools identify a user's matching ExeFS/RomFS or extract NUP, create a profile and build the homebrew runtime title. Profile metadata selects a distinct installable title ID and numeric version. The runtime title's entry reads its program ID and finds the matching game.ini on SD. Game modules and RomFS remain on SD; shader and movie packs are derived locally. Settings are per game. A changed runtime build ID requires rebuilding the title; doc-only changes do not. Keep all private data outside git.

Profile parsing combines profile.ini, version metadata where applicable, sorted patch files and ignored local.ini. A module_id is checked against the local NSO build-ID prefix. Generator new derives numeric version from the updates directory and does not generate module_id entries. Always verify these against 1.8.0; no guessed addresses. The actual profile format supports main, rtld, sdk, subsdk0–9, NRO modules and a code cave. The patch planner validates old instruction/data words, resolves branch destinations, applies to appropriate text or read-only data and checks range; generated cave assembly uses scripts/o2n_cave.py. Preserve option choices, ABI and untouched registers; no generic runtime hard-coded title IDs.

## Boot sequence

src/runtime/boot.c: runtime build-ID reporting; synthetic self-test; discovery and NPDM parsing; NSO header/segment validation/decompression via common/nso.c and common/codec.c; module layout and contiguous destination arena (layout.c); scan executable words for rewrites, reserve stubs and hooks; load modules, rewrite, hook exported SDK functions and apply checked profile patches; set memory permissions; establish SVC gate, services, guest heap and RomFS; start graphics service and game thread; supervisor monitors execution and reports/cleans up. Dynamically loaded NROs have their own path in runtime/ro.c and runtime/boot.c; patch and identify each separately. boot_stop=selftest/map/run provide diagnostic stop points; map test ends before RomFS startup and therefore cannot establish RomFS readiness.

## Cortex-A57 rewriting

src/runtime/rewrite.c (classify, inplace, scan, apply, emit_lse_amo, emit_cas), gate_asm.s, selftest.c. Compatible instructions remain unmodified. Selected pointer-authentication register forms and XPAC become NOP; RETAA/RETAB become RET; authenticated indirect branches/calls become BR/BLR with matching register. Specific STG without writeback and SB become NOP in this compatibility model. LDAPR becomes LDAR. LSE read-modify-write/SWP and CAS are lowered to exclusive-load/store retry stubs, with size, sign, acquire/release and register preservation handled by emitter. SVC gets a gate trampoline; selected counter reads are rewritten when scale_ticks is enabled. This is a compatibility tradeoff, not preservation of all architectural security properties. PACGA, authenticated loads, CASP, many MTE variants, LDAPUR/STLUR etc are classified unsupported; apply refuses when unsupported sites exist. Treat the scanner as a known-pattern implementation, not exhaustive detection of every ARM extension. Audit actual MKW modules before extending; validate flags, registers, SP, memory ordering, zero register and overlapping operands using synthetic cases.

## Horizon and SDK

gate.c/gate_asm.s capture guest SVC arguments and call compatible real SVCs or implement guest-specific results: SetHeapSize, QueryMemory, GetInfo, thread creation/core mask, memory mapping, system ticks, IPC, exit/debug. NPDM's allowed syscalls and Switch 2 metadata feed configuration; main core and masks are mapped to available application cores, not all four physical cores. SleepThread yields are bounded (20 us for selected yield cases). IPC/iface provide local service objects and routes, and forward compatible calls; inspect actual commands, buffer direction and handle lifetime. s2only.c contains stand-ins for guest-display/streaming features, Joy-Con mouse and SDK-specific NIFM. No assumption that every SDK21 service exists. Graphics and codec hooks are installed by exports; missing symbols and unsupported calls must be observed, not invented. Movie/vdec protocol includes deferred event signaling on an SDK-created thread, worker decoding and cancellation on Stop/destruction; vdec.c explicitly credits nxnative MIT. Keep event and buffer lifetime and synchronization. Video conversion is optional and local.

Thread constraints: GAME_THREAD_OBJS in app/Makefile cannot depend on newlib/libnx thread state; native SDK TLS differs. gfx_service.c owns deko3d/libnx work on a separate service thread, priority 26, ideal core 2, mask 0x7. It avoids starvation seen by upstream with a spinning game thread. It blocks idle; avoid adding competing busy workers. src/runtime/README.md is the authoritative file-role map.

## Transfer to MKW

First gather all 1.8.0 module IDs, instruction census and imports/exports. Use known native rewrites before considering new ones. Compare references' SDK21 service contracts to gate/IPC/iface/s2only and real boot traces. Keep game-specific fixes in the profile. Use stock clocks and logs to isolate first failure. No full AOT/host runtime import.
