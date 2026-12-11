// Exact MAIN 1.8.0, Build ID d00e4f399e411d0613aa8d26b1c02fef.
// The engine's init array entry +0xee1d50 tails to +0xee1d70.
// At +0xee1dbc it calls AllocateTlsSlot, then reloads the core count
// from +0x375e9b0 before constructing masks and the capped count.
// Set the engine count before that reload, not after threads exist.
// Preserve x0..x8, LR, SP, flags and all callee-saved registers.
// x9/x10 are caller-saved; tail to the exact original TLS allocation.
//! base = 0x100
//! patch = main+0xee1dbc 0x94733651 bl:{core_budget} Use three native engine cores before generating worker masks
.text
core_budget:
    movz x9, #0xcbf0
    movk x9, #0x287, lsl #16
    add x9, x30, x9
    mov w10, #3
    str w10, [x9]
    b main_2baf700
