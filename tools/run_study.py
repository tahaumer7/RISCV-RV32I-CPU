#!/usr/bin/env python3
"""Branch-handling study: build Verilator models for each configuration,
run every benchmark, and write results/data/*.csv.

usage: run_study.py [--quick]
"""
import argparse, csv, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VL = os.path.join(ROOT, "build", "vl")
BENCH = os.path.join(ROOT, "build", "bench")
DATA = os.path.join(ROOT, "results", "data")
RTL = ["tb/tb_top.v", "rtl/common/rv_alu.v", "rtl/common/rv_regfile.v", "rtl/common/rv_decode.v",
       "rtl/common/rv_lsu.v"]
PIPE = ["rtl/pipeline/rv_bpred.v", "rtl/pipeline/rv32i_pipe.v"]
SINGLE = ["rtl/single_cycle/rv32i_single.v"]

BENCHES = ["coremark", "dhrystone", "median", "qsort", "rsort", "towers", "vvadd",
           "multiply", "memcpy", "fib", "nqueens", "crc32", "bsearch"]
MUL_VARIANTS = ["coremark_swap", "coremark_bmul"]   # software-multiply co-design study
SCHEMES = {0: "static-NT", 1: "BTFN", 2: "bimodal", 3: "gshare", 4: "gshare+RAS"}
DEFAULT = dict(BTB_BITS=6, PHT_BITS=8, GHR_BITS=8, RAS_DEPTH=4)
SMALL = [("bimodal (small)", 2, dict(BTB_BITS=4, PHT_BITS=6, GHR_BITS=6, RAS_DEPTH=2)),
         ("gshare+RAS (small)", 4, dict(BTB_BITS=4, PHT_BITS=6, GHR_BITS=6, RAS_DEPTH=2))]


def model(name, pipe=True, **params):
    out = os.path.join(VL, name)
    exe = os.path.join(out, "Vtb")
    if os.path.exists(exe):
        return exe
    os.makedirs(out, exist_ok=True)
    cmd = ["verilator", "--binary", "--timing", "-j", "4", "-O3", "-Wno-fatal", "-Wno-lint", "-Wno-style",
           "-Irtl/common", "--top-module", "tb_top", "-Mdir", out, "-o", "Vtb"]
    if pipe:
        cmd.append("-DPIPE")
    cmd += [f"-G{k}={v}" for k, v in params.items()]
    cmd += RTL + (PIPE if pipe else SINGLE)
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stdout + r.stderr)
    return exe


COREMARK_OK = ["seedcrc          : 0xe9f5", "[0]crclist       : 0xe714",
               "[0]crcmatrix     : 0x1fd7", "[0]crcstate      : 0x8e3a"]


def run(exe, bench):
    out = subprocess.run([exe, f"+hex={os.path.join(BENCH, bench + '.hex')}", "+maxcycles=200000000"],
                         capture_output=True, text=True).stdout
    m = re.search(r"RESULT (\w+).*?cycles=(\d+) instret=(\d+)", out)
    ok = m and m.group(1) == "PASS"
    if bench.startswith("coremark"):
        ok = ok and all(s in out for s in COREMARK_OK)
    row = dict(bench=bench, ok=int(bool(ok)), cycles=int(m.group(2)), instret=int(m.group(3)))
    p = re.search(r"PERF (.*)", out)
    if p:
        row.update({k: int(v) for k, v in (kv.split("=") for kv in p.group(1).split())})
    return row


def sweep(rows_out, label, exe, extra, benches=None):
    with ThreadPoolExecutor(8) as ex:
        for r in ex.map(lambda b: run(exe, b), benches or BENCHES):
            r.update(extra)
            r["config"] = label
            rows_out.append(r)
            flag = "" if r["ok"] else "   <-- FAILED"
            print(f"  {label:28s} {r['bench']:10s} CPI={r['cycles'] / r['instret']:.3f}{flag}", flush=True)


def write(path, rows):
    keys = []
    for r in rows:
        keys += [k for k in r if k not in keys]
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, keys)
        w.writeheader()
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="main comparison only, no size sweeps")
    ap.add_argument("--small-only", action="store_true", help="add the small configs to schemes.csv")
    a = ap.parse_args()
    os.makedirs(DATA, exist_ok=True)
    if a.small_only:
        rows = [r for r in csv.DictReader(open(os.path.join(DATA, "schemes.csv"))) if r["config"] not in [n for n, _, _ in SMALL]]
        for name, bp, p in SMALL:
            sweep(rows, name, model(name.replace(" ", "_").replace("(", "").replace(")", "").replace("+", "_"),
                                    BP=bp, **p), dict(scheme=name, BP=bp, **p), BENCHES + MUL_VARIANTS)
        write(os.path.join(DATA, "schemes.csv"), rows)
        return

    # 1. main comparison: single-cycle + 5 schemes at default table sizes
    rows = []
    allb = BENCHES + MUL_VARIANTS
    sweep(rows, "single-cycle", model("single", pipe=False), dict(scheme="single-cycle", BP=-1), allb)
    for bp, name in SCHEMES.items():
        sweep(rows, name, model(f"bp{bp}", BP=bp, **DEFAULT), dict(scheme=name, BP=bp, **DEFAULT), allb)
    # small-table variants (chosen from the sweeps below)
    for name, bp, p in SMALL:
        sweep(rows, name, model(name.replace(" ", "_").replace("(", "").replace(")", "").replace("+", "_"),
                                BP=bp, **p), dict(scheme=name, BP=bp, **p), allb)
    write(os.path.join(DATA, "schemes.csv"), rows)
    if a.quick:
        return

    # 2. table-size sweeps
    rows = []
    for bp in (2, 3):
        for pht in (4, 6, 8, 10, 12):
            p = dict(DEFAULT, PHT_BITS=pht, GHR_BITS=pht)
            sweep(rows, f"{SCHEMES[bp]} PHT={1 << pht}", model(f"bp{bp}_pht{pht}", BP=bp, **p),
                  dict(scheme=SCHEMES[bp], BP=bp, sweep="PHT", **p))
    for btb in (2, 3, 4, 5, 6, 7, 8):
        p = dict(DEFAULT, BTB_BITS=btb)
        sweep(rows, f"gshare+RAS BTB={1 << btb}", model(f"bp4_btb{btb}", BP=4, **p),
              dict(scheme="gshare+RAS", BP=4, sweep="BTB", **p))
    for ras in (1, 2, 4, 8):
        p = dict(DEFAULT, RAS_DEPTH=ras)
        sweep(rows, f"gshare+RAS RAS={ras}", model(f"bp4_ras{ras}", BP=4, **p),
              dict(scheme="gshare+RAS", BP=4, sweep="RAS", **p))
    write(os.path.join(DATA, "sweeps.csv"), rows)


if __name__ == "__main__":
    main()
