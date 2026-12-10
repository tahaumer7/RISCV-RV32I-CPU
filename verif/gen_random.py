#!/usr/bin/env python3
"""Random RV32I program generator for differential testing.

Programs are dense in the cases that break pipelines: back-to-back
dependencies, load-use pairs, stores followed by loads, taken and
not-taken branches, counted loops, calls/returns and indirect jumps.
Every program terminates by storing 1 to TOHOST.

usage: gen_random.py <seed> <out.S> [n_items]
Register conventions: x31 = data base pointer (never written),
x30 = loop counter, x1 = link register inside functions.
"""
import random
import sys

R_ALU = ["add", "sub", "sll", "slt", "sltu", "xor", "srl", "sra", "or", "and"]
I_ALU = ["addi", "slti", "sltiu", "xori", "ori", "andi"]
I_SH = ["slli", "srli", "srai"]
BR = ["beq", "bne", "blt", "bge", "bltu", "bgeu"]
LD = [("lb", 1), ("lh", 2), ("lw", 4), ("lbu", 1), ("lhu", 2)]
ST = [("sb", 1), ("sh", 2), ("sw", 4)]


class Gen:
    def __init__(self, seed):
        self.r = random.Random(seed)
        self.lbl = 0
        self.recent = [5, 6, 7]

    def label(self):
        self.lbl += 1
        return f"L{self.lbl}"

    def src(self):
        r = self.r
        if r.random() < 0.6:
            return r.choice(self.recent)      # create a RAW dependency
        return r.choice([0] + list(range(1, 30)))

    def dst(self, no_link=False):
        r = self.r
        pool = [0] + [i for i in range(1, 30) if not (no_link and i in (1, 5))]
        d = r.choice(pool)
        if d:
            self.recent = (self.recent + [d])[-3:]
        return d

    def imm12(self):
        return self.r.choice([0, 1, -1, 2047, -2048, self.r.randint(-2048, 2047)])

    def simple(self, no_link=False):
        r = self.r
        k = r.random()
        if k < 0.30:
            return [f"{r.choice(R_ALU)} x{self.dst(no_link)}, x{self.src()}, x{self.src()}"]
        if k < 0.50:
            return [f"{r.choice(I_ALU)} x{self.dst(no_link)}, x{self.src()}, {self.imm12()}"]
        if k < 0.58:
            return [f"{r.choice(I_SH)} x{self.dst(no_link)}, x{self.src()}, {r.randint(0, 31)}"]
        if k < 0.63:
            return [f"lui x{self.dst(no_link)}, {r.randint(0, 0xFFFFF)}"]
        if k < 0.66:
            return [f"auipc x{self.dst(no_link)}, {r.randint(0, 0xFFFFF)}"]
        if k < 0.84:
            op, sz = r.choice(LD)
            d = self.dst(no_link)
            seq = [f"{op} x{d}, {r.randrange(0, 1024, sz)}(x31)"]
            if d and r.random() < 0.5:   # immediate use -> load-use hazard
                seq.append(f"add x{self.dst(no_link)}, x{d}, x{self.src()}")
            return seq
        op, sz = r.choice(ST)
        off = r.randrange(0, 1024, sz)
        seq = [f"{op} x{self.src()}, {off}(x31)"]
        if r.random() < 0.4:             # store -> load forwarding through memory
            lop, lsz = r.choice([l for l in LD if l[1] <= sz])
            seq.append(f"{lop} x{self.dst(no_link)}, {off}(x31)")
        return seq

    def block(self, depth, no_link=False, allow_call=True):
        r = self.r
        k = r.random()
        if k < 0.60 or depth > 1:
            return self.simple(no_link)
        if k < 0.75:   # forward branch over a few instructions
            l = self.label()
            body = []
            for _ in range(r.randint(1, 4)):
                body += self.simple(no_link)
            return [f"{r.choice(BR)} x{self.src()}, x{self.src()}, {l}"] + body + [f"{l}:"]
        if k < 0.85 and depth == 0 and not no_link:   # counted loop (x30 is the counter)
            l = self.label()
            body = []
            for _ in range(r.randint(1, 5)):
                body += self.block(depth + 1, no_link, allow_call)
            return [f"li x30, {r.randint(1, 12)}", f"{l}:"] + body + \
                   ["addi x30, x30, -1", f"bnez x30, {l}"]
        if k < 0.93 and allow_call:    # call / return
            return [f"jal x1, fn{r.randint(0, 3)}"]
        # indirect jump (jalr) to a label
        l = self.label()
        link = r.choice([0, 0, 1]) if not no_link else 0
        seq = [f"la x29, {l}", f"jalr x{link}, 0(x29)"]
        seq += self.simple(no_link)    # skipped instruction
        return seq + [f"{l}:"]

    def program(self, n):
        r = self.r
        out = [".section .text.init", ".globl _start", "_start:",
               "li x31, 0x20000"]
        for i in range(1, 30):
            out.append(f"li x{i}, {r.randint(-2**31, 2**31 - 1)}")
        for i in range(0, 1024, 4):     # seed the data area
            if r.random() < 0.3:
                out.append(f"sw x{r.randint(1, 29)}, {i}(x31)")
        for _ in range(n):
            out += self.block(0)
        out += ["li x29, 0x10000000", "li x28, 1", "sw x28, 0(x29)", "1: j 1b"]
        for f in range(4):
            out.append(f"fn{f}:")
            for _ in range(r.randint(1, 6)):
                out += self.block(1, no_link=True, allow_call=False)
            out.append("ret")
        return "\n".join("    " + l if not l.endswith(":") else l for l in out) + "\n"


if __name__ == "__main__":
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 300
    open(sys.argv[2], "w").write(Gen(int(sys.argv[1])).program(n))
