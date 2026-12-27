# Cortex-A57 FP16 vector FNEG

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](../final-status.md).

MKW 1.8.0 private ISA inventory (SDK identity pinned in profile 917504) finds four vector FP16 FNEG sites in the SDK UTF-16 search implementation, at RVAs 0x151a90, 0x151ae0, 0x151b1c and 0x151b48. The previous classifier did not recognize these instructions. The mnemonics and operands were cross-checked against the indexed ISA sites; opcode encodings independently assembled with clang targeting ARMv8.2-A+FP16. No original instruction words or code are distributed.

The existing rewriter now recognizes vector 4H/8H FNEG and emits ARMv8.0 integer NEON MOVI/EOR. It flips the sign bits (including NaNs, signed zero and subnormal bit patterns) without performing floating-point arithmetic or touching FPCR/FPSR/NZCV. For overlapping operands, it saves/restores one Q register on a 16-byte aligned stack; distinct operands need no spill. The 4H form clears the upper half. The stub uses at most five words, including the return branch.

Host tests exercise all register combinations, both widths, all binary16 bit patterns and emission bounds. They model emitted instructions, not a physical ARM execution. No claim about other FP16 opcodes, performance or gameplay is made. No additional hardware test requested.
