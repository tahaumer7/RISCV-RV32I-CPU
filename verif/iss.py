#!/usr/bin/env python3
"""rv32i ISS - a small instruction-set simulator used as the golden model.

It writes a retirement trace in exactly the format of tb/tb_top.v so the
RTL can be checked instruction by instruction:

    <pc> <insn> <rd> <rd_wdata> [M <addr> <wdata> <wmask>]

usage: iss.py program.hex trace.out [--max N]
"""
import sys

TOHOST = 0x1000_0000
MEM_BYTES = 256 * 1024
M32 = 0xFFFF_FFFF


def sx(v, bits):
    v &= (1 << bits) - 1
    return v - (1 << bits) if v >> (bits - 1) else v


def run(hexfile, tracefile, max_steps=5_000_000):
    mem = bytearray(MEM_BYTES)
    with open(hexfile) as f:
        for i, line in enumerate(l for l in f if l.strip()):
            mem[4 * i:4 * i + 4] = int(line, 16).to_bytes(4, "little")
    x = [0] * 32
    pc = 0
    out = open(tracefile, "w")

    def rd32(a):
        if a >> 28:
            return 0
        a &= MEM_BYTES - 1
        return int.from_bytes(mem[a & ~3:(a & ~3) + 4], "little")

    for _ in range(max_steps):
        ins = rd32(pc)
        op, rd, f3 = ins & 0x7F, (ins >> 7) & 31, (ins >> 12) & 7
        rs1, rs2, f7 = (ins >> 15) & 31, (ins >> 20) & 31, ins >> 25
        a, b = x[rs1], x[rs2]
        imm_i = sx(ins >> 20, 12)
        imm_s = sx(((ins >> 25) << 5) | ((ins >> 7) & 31), 12)
        imm_b = sx(((ins >> 31) << 12) | (((ins >> 7) & 1) << 11) | (((ins >> 25) & 63) << 5) | (((ins >> 8) & 15) << 1), 13)
        imm_u = ins & 0xFFFFF000
        imm_j = sx(((ins >> 31) << 20) | (((ins >> 12) & 255) << 12) | (((ins >> 20) & 1) << 11) | (((ins >> 21) & 1023) << 1), 21)
        npc, wb, mem_w, halt = (pc + 4) & M32, None, None, False

        def alu(f3, a, b, alt):
            sh = b & 31
            if f3 == 0: return (a - b if alt else a + b) & M32
            if f3 == 1: return (a << sh) & M32
            if f3 == 2: return int(sx(a, 32) < sx(b, 32))
            if f3 == 3: return int(a < b)
            if f3 == 4: return a ^ b
            if f3 == 5: return (sx(a, 32) >> sh) & M32 if alt else a >> sh
            if f3 == 6: return a | b
            return a & b

        if op == 0x37: wb = imm_u
        elif op == 0x17: wb = (pc + imm_u) & M32
        elif op == 0x6F: wb, npc = (pc + 4) & M32, (pc + imm_j) & M32
        elif op == 0x67: wb, npc = (pc + 4) & M32, ((a + imm_i) & M32) & ~1
        elif op == 0x63:
            t = {0: a == b, 1: a != b, 4: sx(a, 32) < sx(b, 32), 5: sx(a, 32) >= sx(b, 32),
                 6: a < b, 7: a >= b}[f3]
            if t: npc = (pc + imm_b) & M32
        elif op == 0x03:
            ad = (a + imm_i) & M32
            w = rd32(ad) >> (8 * (ad & 3))
            wb = {0: sx(w, 8) & M32, 1: sx(w, 16) & M32, 2: w & M32, 4: w & 0xFF, 5: w & 0xFFFF}[f3]
        elif op == 0x23:
            ad = (a + imm_s) & M32
            if f3 == 0: wd, mk = (b & 0xFF) * 0x01010101, 1 << (ad & 3)
            elif f3 == 1: wd, mk = (b & 0xFFFF) * 0x00010001, 0xC if ad & 2 else 0x3
            else: wd, mk = b, 0xF
            mem_w = (ad, wd, mk)
            if ad >> 28 == 0:
                base = ad & (MEM_BYTES - 1) & ~3
                for k in range(4):
                    if mk >> k & 1:
                        mem[base + k] = (wd >> (8 * k)) & 0xFF
            elif ad == TOHOST:
                halt = True
        elif op == 0x13:
            alt = (f3 == 5) and bool(f7 & 0x20)
            wb = alu(f3, a, imm_i & M32, alt)
        elif op == 0x33:
            wb = alu(f3, a, b, bool(f7 & 0x20))
        elif op == 0x0F:
            pass
        else:
            print(f"ISS: trap at pc={pc:08x} insn={ins:08x}")
            break

        rdo, val = (rd, wb) if (wb is not None and rd != 0) else (0, 0)
        if rdo:
            x[rdo] = val
        line = f"{pc:08x} {ins:08x} {rdo} {val:08x}"
        if mem_w:
            line += f" M {mem_w[0]:08x} {mem_w[1]:08x} {mem_w[2]:x}"
        out.write(line + "\n")
        pc = npc
        if halt:
            break
    out.close()


if __name__ == "__main__":
    mx = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 5_000_000
    run(sys.argv[1], sys.argv[2], mx)
