#!/usr/bin/env python3
"""Cross-compile the benchmark suite to $readmemh images in build/bench/."""
import os, subprocess, sys, glob

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PFX = os.environ.get("RISCV_PREFIX", "riscv64-unknown-elf-")
RVT = os.path.join(ROOT, "third_party", "riscv-tests", "benchmarks")
CM = os.path.join(ROOT, "third_party", "coremark")
OUT = os.path.join(ROOT, "build", "bench")
CFLAGS = ["-march=rv32i", "-mabi=ilp32", "-O2", "-ffreestanding", "-fno-builtin",
          "-fno-common", "-nostdlib", "-nostartfiles", "-static",
          "-Wl,--no-warn-rwx-segments", "-Wno-implicit-int", "-Wno-implicit-function-declaration",
          "-I" + os.path.join(ROOT, "sw/common"), "-I" + os.path.join(ROOT, "sw/common/include")]
RT = [os.path.join(ROOT, "sw/common/crt0.S"), os.path.join(ROOT, "sw/common/lib.c")]

def rvt(name, *files):
    d = os.path.join(RVT, name)
    return [os.path.join(d, f) for f in files], ["-I" + d]

BENCHES = {
    # riscv-tests benchmark kernels
    "median":   rvt("median", "median_main.c", "median.c"),
    "qsort":    rvt("qsort", "qsort_main.c"),
    "rsort":    rvt("rsort", "rsort.c"),
    "towers":   rvt("towers", "towers_main.c"),
    "vvadd":    rvt("vvadd", "vvadd_main.c"),
    "multiply": rvt("multiply", "multiply_main.c", "multiply.c"),
    "memcpy":   rvt("memcpy", "memcpy_main.c"),
    "dhrystone": rvt("dhrystone", "dhrystone_main.c", "dhrystone.c"),
    # branch-focused kernels written for this project
    "fib":     ([os.path.join(ROOT, "sw/bench/fib/fib.c")], []),
    "nqueens": ([os.path.join(ROOT, "sw/bench/nqueens/nqueens.c")], []),
    "crc32":   ([os.path.join(ROOT, "sw/bench/crc32/crc32.c")], []),
    "bsearch": ([os.path.join(ROOT, "sw/bench/bsearch/bsearch.c")], []),
    # CoreMark (unofficial run: simulated, few iterations)
    "coremark": ([os.path.join(CM, f) for f in ("core_list_join.c", "core_main.c", "core_matrix.c",
                                                "core_state.c", "core_util.c")] +
                 [os.path.join(ROOT, "sw/bench/coremark", f) for f in ("core_portme.c", "ee_printf.c")],
                 ["-I" + CM, "-I" + os.path.join(ROOT, "sw/bench/coremark"), "-DITERATIONS=3",
                  "-DPERFORMANCE_RUN=1", '-DFLAGS_STR="-O2 -march=rv32i"']),
}

# same CoreMark, linked with the branchless software multiply
BENCHES["coremark_bmul"] = (BENCHES["coremark"][0] + [os.path.join(ROOT, "sw/common/mulsi3_branchless.c")],
                            BENCHES["coremark"][1])
# ablation: operand swap only, still branchy
BENCHES["coremark_swap"] = (BENCHES["coremark"][0] + [os.path.join(ROOT, "sw/common/mulsi3_swap.c")],
                            BENCHES["coremark"][1])

def build(name):
    srcs, extra = BENCHES[name]
    elf = os.path.join(OUT, name + ".elf")
    cmd = [PFX + "gcc"] + CFLAGS + extra + ["-T", os.path.join(ROOT, "sw/common/link.ld")] + RT + srcs + ["-lgcc", "-o", elf]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        print(r.stderr); sys.exit(f"build failed: {name}")
    subprocess.run([PFX + "objcopy", "-O", "binary", elf, elf[:-4] + ".bin"], check=True)
    subprocess.run([sys.executable, os.path.join(ROOT, "tools/elf2hex.py"), elf[:-4] + ".bin", elf[:-4] + ".hex"], check=True)
    with open(elf[:-4] + ".dis", "w") as f:
        subprocess.run([PFX + "objdump", "-d", elf], stdout=f, check=True)

if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    names = sys.argv[1:] or list(BENCHES)
    for n in names:
        build(n)
        print(f"built {n}")
