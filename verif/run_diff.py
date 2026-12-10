#!/usr/bin/env python3
"""Differential testing: random programs on the ISS vs every RTL configuration.

Each retired instruction (pc, encoding, destination register and value,
memory write) must match the ISS exactly, in order.

usage: run_diff.py --seeds 0:200 --sims build/sim_single build/sim_pipe_bp0 ...
"""
import argparse, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CC = os.environ.get("RISCV_PREFIX", "riscv64-unknown-elf-") + "gcc"
OBJCOPY = os.environ.get("RISCV_PREFIX", "riscv64-unknown-elf-") + "objcopy"


def sh(cmd):
    subprocess.run(cmd, check=True, capture_output=True)


def load_trace(path):
    lines = []
    for l in open(path):
        lines.append(l.strip())
        if " M 10000000 " in l:      # stop at the TOHOST store
            break
    return lines


ap = argparse.ArgumentParser()
ap.add_argument("--seeds", default="0:50")
ap.add_argument("--items", type=int, default=300)
ap.add_argument("--work", default=os.path.join(ROOT, "build", "diff"))
ap.add_argument("--sims", nargs="+", required=True)
a = ap.parse_args()
os.makedirs(a.work, exist_ok=True)
s0, s1 = map(int, a.seeds.split(":"))

fails, total_insns = 0, 0
for seed in range(s0, s1):
    base = os.path.join(a.work, f"r{seed}")
    subprocess.run([sys.executable, os.path.join(HERE, "gen_random.py"), str(seed), base + ".S", str(a.items)], check=True)
    sh([CC, "-march=rv32i", "-mabi=ilp32", "-nostdlib", "-nostartfiles", "-static",
        "-Wl,--no-warn-rwx-segments", "-T", os.path.join(ROOT, "sw/common/link.ld"), base + ".S", "-o", base + ".elf"])
    sh([OBJCOPY, "-O", "binary", base + ".elf", base + ".bin"])
    sh([sys.executable, os.path.join(ROOT, "tools/elf2hex.py"), base + ".bin", base + ".hex"])
    sh([sys.executable, os.path.join(HERE, "iss.py"), base + ".hex", base + ".iss"])
    ref = load_trace(base + ".iss")
    total_insns += len(ref)
    for sim in a.sims:
        tag = os.path.basename(sim)
        tr = f"{base}.{tag}.trace"
        cmd = (["vvp", "-n", sim] if not os.path.basename(sim).startswith("V") else [sim]) + \
              [f"+hex={base}.hex", f"+trace={tr}", "+maxcycles=2000000"]
        subprocess.run(cmd, capture_output=True, text=True)
        got = load_trace(tr)
        if got != ref:
            fails += 1
            i = next((k for k, (p, q) in enumerate(zip(ref, got)) if p != q), min(len(ref), len(got)))
            print(f"MISMATCH seed={seed} sim={tag} at retire #{i}")
            print(f"   iss: {ref[i] if i < len(ref) else '<end>'}")
            print(f"   rtl: {got[i] if i < len(got) else '<end>'}")
    if (seed - s0 + 1) % 25 == 0:
        print(f"  {seed - s0 + 1} programs checked, {fails} mismatches so far", flush=True)

n = (s1 - s0) * len(a.sims)
print(f"\n{n - fails}/{n} program x core runs matched the ISS "
      f"({s1 - s0} programs, {total_insns} reference instructions each core)")
sys.exit(1 if fails else 0)
