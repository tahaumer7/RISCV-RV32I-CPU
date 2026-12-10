// Minimal bare-metal environment for the official riscv-tests (rv32ui, "p"-style).
// No CSRs or traps: pass/fail is reported by a store to the TOHOST MMIO word.
#ifndef _ENV_RV32I_BARE_H
#define _ENV_RV32I_BARE_H

#define TOHOST_ADDR 0x10000000

#define RVTEST_RV32U .macro init; .endm
#define RVTEST_RV64U RVTEST_RV32U
#define TESTNUM gp

#define RVTEST_CODE_BEGIN        \
        .section .text.init;     \
        .align  2;               \
        .globl _start;           \
_start:                          \
        li gp, 0;

#define RVTEST_CODE_END          \
1:      j 1b;

#define RVTEST_PASS              \
        fence;                   \
        li t5, TOHOST_ADDR;      \
        li t6, 1;                \
        sw t6, 0(t5);            \
2:      j 2b;

#define RVTEST_FAIL              \
        fence;                   \
        slli t6, TESTNUM, 1;     \
        ori  t6, t6, 1;          \
        li t5, TOHOST_ADDR;      \
        sw t6, 0(t5);            \
3:      j 3b;

#define EXTRA_DATA
#define RVTEST_DATA_BEGIN EXTRA_DATA .align 4; .global begin_signature; begin_signature:
#define RVTEST_DATA_END .align 4; .global end_signature; end_signature:

#endif
