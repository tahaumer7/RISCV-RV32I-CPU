#!/usr/bin/env python3
"""Turn results/data/*.csv into the figures and the summary table in README."""
import csv, math, os, json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "results", "data")
FIG = os.path.join(ROOT, "results")

SCHEMES = ["static-NT", "BTFN", "bimodal", "gshare", "gshare+RAS"]
COL = dict(zip(SCHEMES, ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]))
TXT, TXT2, GRID = "#191919", "#666666", "#e6e6e6"
SMALL = ["bimodal (small)", "gshare+RAS (small)"]
BENCHES = ["coremark", "dhrystone", "median", "qsort", "rsort", "towers", "vvadd",
           "multiply", "memcpy", "fib", "nqueens", "crc32", "bsearch"]

plt.rcParams.update({"font.size": 9, "axes.edgecolor": TXT2, "axes.labelcolor": TXT, "xtick.color": TXT2,
                     "ytick.color": TXT2, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
                     "legend.frameon": False, "figure.dpi": 150, "savefig.bbox": "tight"})


def load(name):
    p = os.path.join(DATA, name)
    return list(csv.DictReader(open(p))) if os.path.exists(p) else []


def geomean(xs):
    return math.exp(sum(math.log(x) for x in xs) / len(xs))


def cpi(r):
    return int(r["cycles"]) / int(r["instret"])


rows = load("schemes.csv")
by = {(r["config"], r["bench"]): r for r in rows}
assert all(r["ok"] == "1" for r in rows), "a benchmark failed its self-check"
summary = {}

# ---------- fig1: CPI per benchmark ----------
fig, ax = plt.subplots(figsize=(10, 3.6))
w = 0.16
for i, s in enumerate(SCHEMES):
    xs = [j + (i - 2) * (w + 0.01) for j in range(len(BENCHES))]
    ax.bar(xs, [cpi(by[(s, b)]) - 1 for b in BENCHES], w, bottom=1, color=COL[s], label=s,
           edgecolor="white", linewidth=0.5)
ax.set_xticks(range(len(BENCHES)), BENCHES, rotation=0, fontsize=8)
ax.set_ylim(1, None)
ax.set_ylabel("cycles per instruction (CPI)")
ax.set_title("CPI of the 5-stage pipeline by branch-handling scheme (lower is better; ideal = 1.0)",
             loc="left", color=TXT, fontsize=10)
ax.legend(ncol=5, loc="lower left", bbox_to_anchor=(0, 1.08), fontsize=8)
ax.set_title("")
fig.suptitle("CPI of the 5-stage pipeline by branch-handling scheme (lower is better; 1.0 is ideal)",
             x=0.01, y=1.06, ha="left", color=TXT, fontsize=10)
fig.savefig(os.path.join(FIG, "fig1_cpi_by_benchmark.png"))
plt.close(fig)

# geomean CPI / speedup
gm = {s: geomean([cpi(by[(s, b)]) for b in BENCHES]) for s in SCHEMES}
summary["geomean_cpi"] = gm

# ---------- fig2: CPI stack for CoreMark and Dhrystone ----------
parts = [("load-use stalls", lambda r: int(r["loaduse_stalls"]), "#9c9c9c"),
         ("branch mispredicts", lambda r: 2 * int(r["br_mispred"]), "#257de0"),
         ("jump/return mispredicts", lambda r: 2 * (int(r["ex_flushes"]) - int(r["br_mispred"])), "#f47230"),
         ("decode-stage redirects (JAL, BTFN)", lambda r: int(r["id_redirects"]), "#00b894")]
fig, axes = plt.subplots(1, 2, figsize=(10, 3.2), sharey=True)
for ax, b in zip(axes, ["coremark", "dhrystone"]):
    for i, s in enumerate(SCHEMES):
        r = by[(s, b)]
        n = int(r["instret"])
        bottom = 1.0
        ax.bar(i, 1.0, 0.6, color="#dcdcdc", edgecolor="white", linewidth=1)
        for name, f, c in parts:
            h = f(r) / n
            ax.bar(i, h, 0.6, bottom=bottom, color=c, edgecolor="white", linewidth=1,
                   label=name if (i == 0 and b == "coremark") else None)
            bottom += h
        ax.text(i, cpi(r) + 0.01, f"{cpi(r):.2f}", ha="center", va="bottom", fontsize=8, color=TXT)
    ax.set_xticks(range(len(SCHEMES)), SCHEMES, fontsize=8)
    ax.set_title(b, loc="left", color=TXT, fontsize=10)
    ax.set_ylim(0, 1.55)
axes[0].set_ylabel("CPI (grey = 1 instruction/cycle)")
fig.legend(loc="upper center", ncol=4, bbox_to_anchor=(0.5, 1.06), fontsize=8)
fig.savefig(os.path.join(FIG, "fig2_cpi_stack.png"))
plt.close(fig)

# ---------- fig3: performance vs area ----------
syn = {r["config"]: r for r in load("synth.csv")}
if syn:
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.4))
    for sm in SMALL:
        gm[sm] = geomean([cpi(by[(sm, b)]) for b in BENCHES])
    pts = [(s, gm[s]) for s in SCHEMES + SMALL]
    for ax, metric in zip(axes, ["ipc", "mips"]):
        for name, c in pts:
            sr = syn[name]
            area = int(sr["gate_equiv"]) / 1000
            f = float(sr["fmax_mhz_median"])
            y = 1 / c if metric == "ipc" else f / c
            base = name.replace(" (small)", "")
            small = name != base
            ax.scatter(area, y, s=60, color="white" if small else COL[base], edgecolor=COL[base],
                       linewidth=2, zorder=3)
            off = {"gshare": (-34, 7), "gshare+RAS": (8, 6), "bimodal": (8, -10),
                   "bimodal (small)": (8, -11), "gshare+RAS (small)": (8, 5)}.get(name, (8, 4))
            ax.annotate(name, (area, y), textcoords="offset points", xytext=off, fontsize=8, color=TXT)
        ax.set_xlabel("core size, thousand NAND2 gate equivalents (all tables as flip-flops)")
        ax.set_ylabel("geomean IPC" if metric == "ipc" else "geomean MIPS at ECP5 Fmax")
        ax.set_title("instructions per cycle vs size" if metric == "ipc" else
                     "throughput (IPC x Fmax) vs size", loc="left", color=TXT, fontsize=10)
        ax.set_xlim(15, 75)
    fig.savefig(os.path.join(FIG, "fig3_perf_vs_area.png"))
    plt.close(fig)
    summary["synth"] = syn

# ---------- fig4: table-size sweeps ----------
sw = load("sweeps.csv")
if sw:
    def gcpi(sel):
        return geomean([cpi(r) for r in sel])
    fig, axes = plt.subplots(1, 3, figsize=(10, 3.0), sharey=True)
    ax = axes[0]
    for s in ("bimodal", "gshare"):
        sizes = sorted({int(r["PHT_BITS"]) for r in sw if r.get("sweep") == "PHT" and r["scheme"] == s})
        ys = [gcpi([r for r in sw if r.get("sweep") == "PHT" and r["scheme"] == s and int(r["PHT_BITS"]) == k])
              for k in sizes]
        ax.plot([1 << k for k in sizes], ys, marker="o", color=COL[s], lw=2, ms=6, label=s)
    ax.set_xscale("log", base=2)
    ax.set_xlabel("pattern-history-table entries")
    ax.set_ylabel("geomean CPI (13 benchmarks)")
    ax.legend(fontsize=8)
    for ax, key, lab in ((axes[1], "BTB_BITS", "BTB entries"), (axes[2], "RAS_DEPTH", "RAS entries")):
        tag = "BTB" if key == "BTB_BITS" else "RAS"
        ks = sorted({int(r[key]) for r in sw if r.get("sweep") == tag})
        xs = [(1 << k) if tag == "BTB" else k for k in ks]
        ys = [gcpi([r for r in sw if r.get("sweep") == tag and int(r[key]) == k]) for k in ks]
        ax.plot(xs, ys, marker="o", color=COL["gshare+RAS"], lw=2, ms=6)
        ax.set_xscale("log", base=2)
        ax.set_xlabel(f"{lab} (gshare+RAS)")
    fig.suptitle("Sensitivity to predictor table sizes", x=0.01, ha="left", color=TXT, fontsize=10)
    fig.savefig(os.path.join(FIG, "fig4_table_sweeps.png"))
    plt.close(fig)

# ---------- fig5: software multiply co-design ----------
var = [("coremark", "libgcc __mulsi3"), ("coremark_swap", "swap only"), ("coremark_bmul", "branchless")]
fig, ax = plt.subplots(figsize=(10, 3.0))
vcol = ["#9c9c9c", "#6a4ce2", "#008a17"]
for j, (b, lab) in enumerate(var):
    xs = [i + (j - 1) * 0.26 for i in range(len(SCHEMES))]
    ys = [int(by[(s, b)]["cycles"]) / 1e6 for s in SCHEMES]
    ax.bar(xs, ys, 0.24, color=vcol[j], label=lab, edgecolor="white", linewidth=0.5)
ax.set_xticks(range(len(SCHEMES)), SCHEMES)
ax.set_ylabel("CoreMark cycles (millions, 3 iterations)")
ax.set_title("CoreMark cycles with three software-multiply routines (RV32I has no MUL)",
             loc="left", color=TXT, fontsize=10)
ax.legend(ncol=3, fontsize=8)
fig.savefig(os.path.join(FIG, "fig5_soft_multiply.png"))
plt.close(fig)
summary["coremark_cycles"] = {b: {s: int(by[(s, b)]["cycles"]) for s in SCHEMES + ["single-cycle"]}
                              for b, _ in var}

# ---------- markdown table for the README ----------
lines = ["| Benchmark | " + " | ".join(SCHEMES) + " |", "|---|" + "---:|" * len(SCHEMES)]
for b in BENCHES:
    vals = [cpi(by[(s, b)]) for s in SCHEMES]
    best = min(vals)
    lines.append(f"| {b} | " + " | ".join(f"**{v:.3f}**" if v == best else f"{v:.3f}" for v in vals) + " |")
lines.append("| **geomean** | " + " | ".join(f"**{gm[s]:.3f}**" for s in SCHEMES) + " |")
lines += ["", "| Configuration | Gate equiv. | ECP5 LUT4 | FF | LUT-RAM | BRAM | Fmax (MHz) | geomean CPI | MIPS @ Fmax |",
          "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
for name in ["single-cycle"] + SCHEMES + SMALL:
    if name not in syn:
        continue
    sr = syn[name]
    c = 1.0 if name == "single-cycle" else gm[name]
    f = float(sr["fmax_mhz_median"])
    fm = "n/a*" if name == "single-cycle" else f"{f:.1f}"
    mips = "n/a*" if name == "single-cycle" else f"{f / c:.1f}"
    lines.append(f"| {name} | {int(sr['gate_equiv']):,} | {sr['LUT4']} | {sr['FF']} | {sr['LUTRAM']} | {sr['BRAM']} | "
                 f"{fm} | {c:.3f} | {mips} |")
open(os.path.join(FIG, "cpi_table.md"), "w").write("\n".join(lines) + "\n")
json.dump(summary, open(os.path.join(FIG, "summary.json"), "w"), indent=2)
print("\n".join(lines))
