#!/usr/bin/env python3
"""Synthesise each core configuration for a Lattice ECP5 (LFE5U-25F) with
Yosys + nextpnr and record LUTs, flip-flops, LUT-RAM, block RAM and Fmax.

usage: synth.py [config ...]   (default: all configs used in the study)
"""
import csv, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "build", "synth")
SRC = ["rtl/common/rv_alu.v", "rtl/common/rv_regfile.v", "rtl/common/rv_decode.v", "rtl/common/rv_lsu.v",
       "rtl/pipeline/rv_bpred.v", "rtl/pipeline/rv32i_pipe.v", "rtl/single_cycle/rv32i_single.v",
       "synth/synth_top.v"]
SEEDS = [1, 2, 3]
D = dict(BTB_BITS=6, PHT_BITS=8, GHR_BITS=8, RAS_DEPTH=4)
CONFIGS = {
    "single-cycle": dict(PIPE=0),
    "static-NT":  dict(PIPE=1, BP=0, **D),
    "BTFN":       dict(PIPE=1, BP=1, **D),
    "bimodal":    dict(PIPE=1, BP=2, **D),
    "gshare":     dict(PIPE=1, BP=3, **D),
    "gshare+RAS": dict(PIPE=1, BP=4, **D),
    "bimodal (small)":    dict(PIPE=1, BP=2, BTB_BITS=4, PHT_BITS=6, GHR_BITS=6, RAS_DEPTH=2),
    "gshare+RAS (small)": dict(PIPE=1, BP=4, BTB_BITS=4, PHT_BITS=6, GHR_BITS=6, RAS_DEPTH=2),
}


def synth(name):
    p = CONFIGS[name]
    d = os.path.join(OUT, re.sub(r"[^A-Za-z0-9]+", "_", name))
    os.makedirs(d, exist_ok=True)
    src = " ".join(os.path.join(ROOT, s) for s in SRC)
    chp = "\n".join(f"chparam -set {k} {v} synth_top" for k, v in p.items())
    ys = f"read_verilog -DSYNTHESIS -I{ROOT}/rtl/common {src}\n{chp}\n" \
         f"synth_ecp5 -top synth_top -json {d}/top.json\ntee -o {d}/stat.txt stat\n"
    open(os.path.join(d, "s.ys"), "w").write(ys)
    subprocess.run(["yosys", "-q", "-l", os.path.join(d, "yosys.log"), os.path.join(d, "s.ys")],
                   check=True, capture_output=True)
    stat = open(os.path.join(d, "stat.txt")).read()
    cell = lambda c: int((re.search(rf"\s{c}\s+(\d+)", stat) or [0, 0])[1])
    row = dict(config=name, LUT4=cell("LUT4"), FF=cell("TRELLIS_FF"), LUTRAM=cell("TRELLIS_DPR16X4"),
               BRAM=cell("DP16KD"), CARRY=cell("CCU2C"))
    # technology-neutral size: generic NAND/NOR/NOT gates + flip-flops (all
    # memories flattened), expressed in NAND2 gate equivalents (GE):
    # NAND2 = NOR2 = 1, NOT = 0.5, MUX2 = 2.5, any flip-flop = 6
    gys = f"read_verilog -DSYNTHESIS -I{ROOT}/rtl/common {src}\n{chp}\n" \
          f"synth -flatten -top synth_top\nmemory_map\nopt -full\nabc -g cmos2\nopt_clean\n" \
          f"tee -o {d}/gates.txt stat -tech cmos\n"
    open(os.path.join(d, "g.ys"), "w").write(gys)
    subprocess.run(["yosys", "-q", os.path.join(d, "g.ys")], check=True, capture_output=True)
    g = open(os.path.join(d, "gates.txt")).read()
    ge = 0.0
    for cname, n in re.findall(r"\$(_?\w+?_?)\s+(\d+)", g):
        n = int(n)
        if cname in ("_NAND_", "_NOR_"): ge += n
        elif cname == "_NOT_": ge += 0.5 * n
        elif "DFF" in cname: ge += 6 * n
        elif cname in ("mux", "_MUX_"): ge += 2.5 * n
    row["gate_equiv"] = round(ge)
    row["ff_generic"] = sum(int(n) for c, n in re.findall(r"\$(_?\w+?_?)\s+(\d+)", g) if "DFF" in c)
    fmax = []
    for seed in SEEDS:
        rep = os.path.join(d, f"report{seed}.json")
        subprocess.run(["nextpnr-ecp5", "--25k", "--package", "CABGA381", "--json", f"{d}/top.json",
                        "--freq", "200", "--seed", str(seed), "--report", rep, "--quiet",
                        "--lpf-allow-unconstrained"], capture_output=True)
        try:
            r = json.load(open(rep))
            fmax.append(r["fmax"]["$glbnet$clk"]["achieved"] if "$glbnet$clk" in r["fmax"]
                        else list(r["fmax"].values())[0]["achieved"])
            util = r["utilization"]
            row["slices_TRELLIS_COMB"] = util.get("TRELLIS_COMB", {}).get("used")
        except Exception as e:
            print(f"{name}: nextpnr seed {seed} failed ({e})")
    row["fmax_mhz_median"] = sorted(fmax)[len(fmax) // 2] if fmax else None
    row["fmax_mhz_all"] = " ".join(f"{f:.1f}" for f in fmax)
    print(f"{name:12s} GE={row['gate_equiv']} LUT4={row['LUT4']:5d} FF={row['FF']:5d} LUTRAM={row['LUTRAM']:3d} "
          f"BRAM={row['BRAM']} Fmax={row['fmax_mhz_median']}", flush=True)
    return row


if __name__ == "__main__":
    names = sys.argv[1:] or list(CONFIGS)
    with ThreadPoolExecutor(3) as ex:
        rows = list(ex.map(synth, names))
    path = os.path.join(ROOT, "results", "data", "synth.csv")
    if sys.argv[1:] and os.path.exists(path):   # merge with earlier results
        old = [r for r in csv.DictReader(open(path)) if r["config"] not in names]
        rows = old + rows
    os.makedirs(os.path.join(ROOT, "results", "data"), exist_ok=True)
    with open(os.path.join(ROOT, "results", "data", "synth.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
