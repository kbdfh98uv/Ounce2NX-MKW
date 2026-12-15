// MKW 1.8.0 only. Leave the core count, TLS, both derived masks, the
// six-lane data structures and the separate +b30920 manager intact.
//! base = 0x100
//! patch = main+0xdcb560 0x97f58c04 bl:{construct} Budget the general job pool
//! patch = main+0xdcb704 0x97f58b9b bl:{construct} Budget the configurable job pool
//! patch = main+0xdcd504 0x97f5841b bl:{construct} Budget the secondary job pool
//! patch = main+0x8c8c0 0xb9411276 bl:{dispatch} Project ready job graph before wake
//! patch = main+0x8db68 0xb9411276 bl:{dispatch} Project inline job graph before wake
//! patch = main+0x281bea0 0xb9411276 bl:{dispatch} Project split job graph before activation
//! patch = main+0x8c74c 0xb980028a bl:{join_inline} Keep published caller on inline join
//! patch = main+0x8e520 0xb980026a bl:{join} Keep published caller on normal join
//! patch = main+0x8ec34 0x94ac8563 bl:{idle} Recheck the worker stop bit after an idle wait
.text
construct:
    // Only the default all-cores request. The original constructor owns
    // the include-zero byte, popcount, array, stacks, events and starts.
    ldr w9, [x2, #0x24]
    cmn w9, #1
    b.ne unchanged
    ldrb w9, [x2, #0x10]
    cmp w9, #1
    b.hi unchanged
    stp x29, x30, [sp, #-64]!
    mov x29, sp
    ldp x9, x10, [x2]
    stp x9, x10, [sp, #16]
    ldp x9, x10, [x2, #16]
    stp x9, x10, [sp, #32]
    ldp x9, x10, [x2, #32]
    stp x9, x10, [sp, #48]
    add x2, sp, #16
    mov w9, #7
    str w9, [x2, #0x24]
    bl main_b2e570
    ldp x29, x30, [sp], #64
    ret
unchanged:
    b main_b2e570

// After both original TLS lookups and any current-core fallbacks.
// x19 = pool, w21 = published caller, w20 = worker exclusion.
// Only operate on a complete dense {0,1,2} or {1,2} pool before wake.
// Leave ready queues, dependencies, callbacks and ordinal bitmap alone.
dispatch:
    mov x2, x19
    mov w3, wzr
    b check_pool

// Both join paths sample the core again before stopping the worker
// that the caller replaces. w0 is this third sample. Do not stop a
// different, active worker or change the lane observed by pinned jobs.
join_inline:
    mov x2, x20
    b check_join
join:
    mov x2, x19
check_join:
    ldr w4, [x2, #0x108]
    cmp w4, w0
    b.eq load_count
    cmp w4, #5
    ccmp w0, #5, #2, ls
    b.hi load_count
    mov w3, #1
check_pool:
    ldp w9, w10, [x2]
    cmp w9, w10
    b.ne unmatched
    sub w10, w9, #2
    cmp w10, #1
    b.hi unmatched
    ldr x11, [x2, #8]
    cbz x11, unmatched
    // Walk backwards. In both shapes the last worker has mask 4.
    mov w12, #4
verify_worker:
    sub w9, w9, #1
    ldr x13, [x11, x9, lsl #3]
    cbz x13, unmatched
    ldr x13, [x13, #8]
    cbz x13, unmatched
    ldr w13, [x13, #0xb0]
    cmp w13, w12
    b.ne unmatched
    lsr w12, w12, #1
    cbnz w9, verify_worker
    cbnz w3, check_participant
    // w12 = 0 if core zero exists, 1 otherwise. Lanes 4/5 share
    // workers 1/2. Lane 3 shares 0, or 1 when 0 has no worker.
    ldr w9, [x19, #0x110]
    cbz w9, submit
    cmp w9, #0x3f
    b.hi submit
    and w10, w9, #7
    ubfx w11, w9, #4, #2
    orr w10, w10, w11, lsl #1
    ubfx w11, w9, #3, #1
    lsl w11, w11, w12
    orr w10, w10, w11
    str w10, [x19, #0x110]

    // The inline dispatcher can reuse the constructor mask (already
    // reduced) with six-lane descriptors. Resolve each high pin to an
    // actual selected lane even in that case. Keep pins to a participating
    // caller, including a caller on 3..5. Worker 0 is optional.
    bic w6, w10, w12
    ldrb w7, [x19, #0x11c]
    tst w7, #1
    csinv w7, w21, wzr, ne
    // An unpinned caller can migrate between the two samples. Exclude
    // exactly the lane the engine will publish for this batch. Leave
    // worker-only batches and out-of-range identities untouched.
    cmp w7, #5
    ccmp w20, #5, #2, ls
    csel w20, w7, w20, ls
    rbit w8, w6
    clz w8, w8
    cmp w6, #0
    csel w8, w8, w7, ne
    cmp w8, #5
    b.hi submit
    ldr x1, [x19, #0x120]
    cbz x1, submit
    // Builders materialize 0x38-byte jobs. A pin of 0x21 means any.
    ldr w13, [x1, #0xa0]
    ldr w14, [x1]
    cmp w13, w14
    b.hi submit
    cbz w13, submit
    ldr x14, [x1, #8]
    cbz x14, submit
next_job:
    ldr w15, [x14, #0xc]
    sub w16, w15, #3
    cmp w16, #2
    b.hi advance
    cmp w15, w7
    b.eq advance
    cmp w16, #0
    csel w16, w12, w16, eq
    lsr w17, w6, w16
    tst w17, #1
    csel w16, w16, w8, ne
    str w16, [x14, #0xc]
advance:
    add x14, x14, #0x38
    subs w13, w13, #1
    b.ne next_job
unmatched:
    cbnz w3, load_count
submit:
    ldr w22, [x19, #0x110]   // replay the displaced selection load
    ret

check_participant:
    // Only the caller registered in slot zero of this live batch can
    // replace a worker. Preserve unrelated or incomplete pool states.
    ldr w9, [x2, #0x110]
    sub w9, w9, #1
    cmp w9, #6
    b.hi load_count
    ldr x9, [x2, #0x120]
    cbz x9, load_count
    ldr w10, [x9, #0x30]
    cbz w10, load_count
    ldr x9, [x9, #0x38]
    cbz x9, load_count
    ldr x9, [x9]
    add x10, x2, #0x10
    cmp x9, x10
    csel w0, w4, w0, eq
load_count:
    ldrsw x10, [x2]          // replay the displaced worker count load
    ret

idle:
    // Only the empty-mailbox wait. The SDK timeout is a reason to
    // recheck, never a completion. The engine publishes stop at ctx+10
    // and the idle event is at ctx+d0. Mirror the +8e8d4 stop edge.
    // Leave the completion waits and the real worker epilogue intact.
    stp x19, x30, [sp, #-16]!
    mov x19, x0
    movz x1, #0x20, lsl #16
    bl main_2bb01b0
    sub x9, x19, #0xc0
    ldar w9, [x9]
    ldp x19, x30, [sp], #16
    tbnz w9, #1, stopped
    ret
stopped:
    b main_8f83c
