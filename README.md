# RV32I CPU in Verilog: single-cycle and 5-stage pipeline, with a branch-handling study

[![CI](https://github.com/tahaumer7/RISCV-RV32I-CPU/actions/workflows/ci.yml/badge.svg)](https://github.com/tahaumer7/RISCV-RV32I-CPU/actions/workflows/ci.yml)
![Verilog](https://img.shields.io/badge/HDL-Verilog--2005-blue)
![ISA](https://img.shields.io/badge/ISA-RV32I-informational)
![License](https://img.shields.io/badge/license-MIT-green)

This repository contains two RISC-V RV32I processor cores written from scratch in synthesizable Verilog:

- a **single-cycle core**;
- a **classic 5-stage pipeline** (IF, ID, EX, MEM, WB) with full forwarding, load-use stalls and five selectable branch-handling schemes.

Both cores pass the official [riscv-tests](https://github.com/riscv-software-src/riscv-tests) `rv32ui` suite. They were also checked instruction by instruction against a reference instruction-set simulator, using **3,000 random-program runs** (500 programs × 6 configurations).

The project also asks a research question.

> **On a small 5-stage RV32I core, which branch-handling scheme gives the best performance for the logic it costs?**

To answer it, five schemes are compared on the same pipeline:

1. static not-taken
2. backward-taken / forward-not-taken (BTFN)
3. bimodal
4. gshare
5. gshare + return-address stack

Each scheme is measured for cycles per instruction (CPI), with every stall cycle attributed to its cause, on 13 workloads including CoreMark and Dhrystone. Each is also synthesised with Yosys + nextpnr for size and Fmax.

## Key results

| | |
|---|---|
| **Correctness** | 41/41 `rv32ui` tests pass on all 6 core configurations. 3,000 random-program runs match the ISS exactly: every retired instruction's PC, result and memory write. |
| **IPC gain** | Dynamic prediction lowers geomean CPI from **1.302** (static not-taken) to **1.078** (gshare + RAS), so **17% fewer cycles**. |
| **Fmax cost** | On a Lattice ECP5, Fmax falls from **52.9 to 44.2 MHz** (−16%). The extra delay comes from checking predicted targets (a 32-bit compare after the target adder) on the redirect path, and from the RAS repair logic. As a result, the full-size predictors gain only 1–8% in real throughput. |
| **Best performance per logic** | A **small bimodal predictor** (16-entry BTB, 64 counters): CPI is within 1.7% of the best, at about half the size of the 64/256-entry predictors. It has the highest throughput: **44.7 MIPS vs 40.6** for static not-taken (+10%). |
| **Software multiply** | On CoreMark, **86.5% of all mispredictions** come from libgcc's software multiply (RV32I has no `MUL`). A short multiply rewrite cuts CoreMark cycles by **15%**. Upgrading the predictor from bimodal to gshare + RAS saves only 0.6% on CoreMark. |

## Contents

- [Architecture](#architecture)
- [Verification](#verification)
- [The branch-handling study](#the-branch-handling-study)
- [Software multiply: where the mispredictions come from](#software-multiply-where-the-mispredictions-come-from)
- [Prior work and what is new here](#prior-work-and-what-is-new-here)
- [Repository layout](#repository-layout)
- [How to run](#how-to-run)
- [Limitations and future work](#limitations-and-future-work)

## Architecture

```mermaid
flowchart LR
  subgraph IF
    PC[PC] --> BP[branch predictor<br/>BTB + PHT + RAS]
  end
  subgraph ID
    DEC[decoder] --> RF[(register file<br/>write-first)]
    DEC --> JAL[JAL / BTFN<br/>redirect]
  end
  subgraph EX
    FWD[forwarding muxes] --> ALU[ALU]
    FWD --> BC[branch compare<br/>+ mispredict check]
  end
  subgraph MEM
    LSU[load/store align]
  end
  subgraph WB
    W[write-back]
  end
  IF --> ID --> EX --> MEM --> WB
  BC -. flush + redirect .-> PC
  JAL -. redirect .-> PC
  BC -. train .-> BP
  W -. forward .-> FWD
  LSU -. forward .-> FWD
```

**Shared units** ([`rtl/common/`](rtl/common)): the ALU, the decoder (immediates, control signals, control-flow class), the register file, and load/store alignment. Both cores use the same decoder, so they execute identical ISA semantics.

**Single-cycle core** ([`rtl/single_cycle/rv32i_single.v`](rtl/single_cycle/rv32i_single.v)) executes one instruction per clock (CPI = 1). Its clock period has to cover instruction fetch, decode, execute, data memory and write-back in a single cycle.

**Pipelined core** ([`rtl/pipeline/rv32i_pipe.v`](rtl/pipeline/rv32i_pipe.v)):

- forwarding EX/MEM → EX and MEM/WB → EX, with a write-first register file so WB → ID needs no extra path;
- a one-cycle stall on a load-use hazard;
- JAL is redirected in ID (1-cycle bubble) when fetch did not predict it;
- branches and JALR resolve in EX (2-cycle penalty on a mispredict);
- instructions that reach EX are never squashed, so EX is the commit point for predictor training;
- ECALL, EBREAK and illegal instructions stop fetch and raise `trap` at WB.

**Branch predictor** ([`rtl/pipeline/rv_bpred.v`](rtl/pipeline/rv_bpred.v)) is selected with the `BP` parameter:

| `BP` | Scheme | How it works |
|---|---|---|
| 0 | static not-taken | Fall through. JAL is still redirected in ID. |
| 1 | BTFN | In ID, backward conditional branches are redirected as taken (1-cycle bubble). |
| 2 | bimodal | A direct-mapped BTB (tag, target, type) plus 2-bit counters indexed by PC. Predicts in IF with zero bubbles. |
| 3 | gshare | As bimodal, but the counters are indexed by PC XOR global history. |
| 4 | gshare + RAS | Adds a return-address stack. It is pushed speculatively at fetch, or in ID for a call the BTB missed, and repaired from a committed copy on a flush. |

The table sizes are parameters (`BTB_BITS`, `PHT_BITS`, `GHR_BITS`, `RAS_DEPTH`). Predictor state is only a hint: every prediction is checked in EX. A wrong prediction therefore costs cycles but never affects correctness, and the differential tests confirm this for every scheme.

## Verification

Three independent checks run in [CI](.github/workflows/ci.yml) on every push.

1. **Official riscv-tests.** All 41 `rv32ui` tests pass on the single-cycle core and on the pipeline with each of the 5 schemes. A minimal bare-metal environment is in [`sw/riscv-tests-env`](sw/riscv-tests-env). `fence_i` (Zifencei) and `ma_data` (misaligned access) are outside the RV32I base and are excluded.
2. **Random differential testing.** [`verif/gen_random.py`](verif/gen_random.py) generates programs that are dense in the cases that break pipelines:
   - back-to-back dependencies and load-use pairs;
   - store→load through memory;
   - taken and not-taken branches and counted loops;
   - calls and returns, and indirect `jalr`.

   Each program runs on a Python ISS ([`verif/iss.py`](verif/iss.py)) and on every RTL configuration. The retirement traces (PC, encoding, destination register and value, memory write) must match exactly. Final run: **500 programs × 6 configurations = 3,000 runs, 0 mismatches**, about 1.78 million reference instructions per configuration.
3. **Mutation checks.** I deliberately broke the RTL twice to confirm the tests can detect a bug:
   - replacing SUB with ADD fails `sub.S`;
   - disabling MEM/WB forwarding fails 41/41 riscv-tests and every random program.

All benchmarks also check their own output. CoreMark's list, matrix and state CRCs match the published 2K performance-run values: `0xe714`, `0x1fd7`, `0x8e3a`.

## The branch-handling study

**Workloads** (`-O2 -march=rv32i`, GCC 13):

- CoreMark (an unofficial run: simulated, 3 iterations);
- Dhrystone 2.1;
- 7 kernels from riscv-tests: median, qsort, rsort, towers, vvadd, multiply, memcpy;
- 4 branch-focused kernels written for this project:
  - recursive `fib`
  - `nqueens` backtracking
  - bitwise `crc32`
  - `bsearch` with random keys

Cycles are counted only inside each benchmark's timed region, with Verilator.

### CPI by benchmark

![CPI by benchmark](results/fig1_cpi_by_benchmark.png)

Geomean CPI over the 13 benchmarks, best per row in bold:

| Benchmark | static-NT | BTFN | bimodal | gshare | gshare+RAS |
|---|---:|---:|---:|---:|---:|
| coremark | 1.414 | 1.335 | 1.171 | 1.181 | **1.164** |
| dhrystone | 1.337 | 1.264 | 1.135 | 1.129 | **1.111** |
| median | 1.398 | 1.330 | 1.256 | **1.164** | **1.164** |
| qsort | 1.356 | 1.379 | **1.197** | 1.252 | 1.252 |
| rsort | 1.066 | 1.033 | **1.000** | 1.001 | 1.001 |
| towers | 1.091 | 1.091 | 1.060 | 1.064 | **1.048** |
| vvadd | 1.248 | 1.125 | **1.002** | 1.007 | 1.007 |
| multiply | 1.581 | 1.437 | **1.063** | 1.065 | 1.065 |
| memcpy | 1.400 | 1.200 | **1.000** | 1.000 | 1.000 |
| fib | 1.218 | 1.259 | 1.096 | **1.016** | **1.016** |
| nqueens | 1.172 | 1.147 | **1.031** | 1.034 | 1.034 |
| crc32 | 1.262 | 1.164 | 1.033 | **1.000** | **1.000** |
| bsearch | 1.489 | 1.342 | **1.158** | 1.188 | 1.188 |
| **geomean** | **1.302** | **1.233** | **1.090** | **1.082** | **1.078** |

The predictor helps most on loop-heavy code:

- `multiply`: 1.58 → 1.06
- `memcpy`: 1.40 → 1.00
- `vvadd`: 1.25 → 1.01

These loops are learned after one iteration. It helps least where branches depend on data, such as `bsearch`, `qsort` and the CoreMark state machine. gshare beats bimodal on correlated branches (`fib`, `crc32`, `median`), but loses on `qsort` and `bsearch`, where global history mainly adds aliasing.

### Where the cycles go

![CPI stack](results/fig2_cpi_stack.png)

Every cycle above CPI = 1 is assigned to a cause by counters in the testbench:

- load-use stall
- branch mispredict (2 cycles)
- jump/return mispredict (2 cycles)
- decode-stage redirect (1 cycle)

Some observations:

- BTFN removes most loop-branch misses but adds decode-stage bubbles for every taken backward branch.
- The return-address stack cuts jump and return mispredicts from 18,754 to 319 on CoreMark, and from 4,507 to 2,007 on Dhrystone. Returns are a small share of these instruction streams, so the overall CPI gain is small.
- Load-use stalls are almost the same for every scheme (2.7% on CoreMark, 4.5% on Dhrystone).

### Performance vs size and Fmax

![Performance vs size](results/fig3_perf_vs_area.png)

| Configuration | Gate equiv. | ECP5 LUT4 | FF | LUT-RAM | BRAM | Fmax (MHz) | geomean CPI | MIPS @ Fmax |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| single-cycle | 16,700 | 2204 | 33 | 32 | 0 | n/a* | 1.000 | n/a* |
| static-NT | 20,608 | 2371 | 453 | 32 | 0 | 52.9 | 1.302 | 40.6 |
| BTFN | 20,485 | 2353 | 453 | 32 | 0 | 51.0 | 1.233 | 41.3 |
| bimodal | 61,481 | 2027 | 631 | 68 | 2 | 46.0 | 1.090 | 42.2 |
| gshare | 61,574 | 2051 | 647 | 68 | 2 | 47.6 | 1.082 | 44.0 |
| gshare+RAS | 65,123 | 2663 | 909 | 68 | 2 | 44.2 | 1.078 | 41.0 |
| bimodal (small) | 32,636 | 2009 | 516 | 56 | 0 | 49.0 | 1.096 | 44.7 |
| gshare+RAS (small) | 34,004 | 2070 | 664 | 56 | 0 | 47.4 | 1.094 | 43.3 |

\* The single-cycle core's critical path runs through the external instruction and data memories. A pin-to-pin Fmax would therefore not be comparable, so it is not reported.

How the size and speed figures were produced:

- **Gate equivalents** come from Yosys generic synthesis with every table flattened to flip-flops (NAND2 = NOR2 = 1, NOT = 0.5, flip-flop = 6). This is a technology-neutral size, like an ASIC estimate.
- **LUT4 / FF / LUT-RAM / BRAM / Fmax** are for a Lattice ECP5 LFE5U-25F with nextpnr, taking the median of 3 placement seeds (spread about ±2 MHz).
- On the FPGA, the BTB and counters fit in LUT-RAM and block RAM, so predictors add little logic. The real cost is timing. The nextpnr critical paths show where:
  - static not-taken: forwarding → branch compare → flush;
  - with a BTB: the ID or EX check that the predicted target equals the computed target (target adder → 32-bit compare → redirect), plus, for gshare + RAS, the RAS repair multiplexer.

**Answer to the research question.** IPC alone says "use the biggest gshare + RAS". Once size and the Fmax penalty are included, the answer changes. A small bimodal predictor (16-entry BTB, 64 counters) is within 1.7% of the best CPI, at about half the size of the full-size predictors. It also gives the highest measured throughput (44.7 MIPS, +10% over static not-taken). The full-size gshare + RAS has the lowest CPI but the lowest Fmax among the dynamic schemes.

### Sensitivity to table sizes

![Table sweeps](results/fig4_table_sweeps.png)

- Beyond 64 entries, the counter table hardly matters for bimodal.
- gshare needs at least 256 entries before its history pays off.
- BTB capacity matters most: going from 4 to 16 entries recovers most of the gain.
- A 1-entry RAS already captures almost all returns in these workloads, which have shallow call depth.

## Software multiply: where the mispredictions come from

A per-PC mispredict log (`+mispred=<file>`) shows that, with gshare + RAS, **86.5% of CoreMark's branch mispredictions are in `__mulsi3`**. This is libgcc's shift-and-add multiply, which GCC calls because RV32I has no `MUL`. Its `if (multiplier bit) add` branch is effectively random, so no predictor can learn it. Overall, 24.9% of CoreMark branches are mispredicted.

I tested two replacements ([`sw/common/`](sw/common)):

- **swap only**: loop over the smaller operand (an ablation);
- **branchless**: the swap, plus the conditional add turned into a mask (`r += a & -(b & 1)`), unrolled to two bits per iteration.

![Soft multiply](results/fig5_soft_multiply.png)

| CoreMark cycles (3 iterations) | static-NT | bimodal | gshare+RAS | single-cycle |
|---|---:|---:|---:|---:|
| libgcc `__mulsi3` | 3.17 M | 2.62 M | 2.61 M | 2.24 M |
| swap only | 2.70 M | 2.31 M | 2.26 M | **1.95 M** |
| branchless (swap + mask) | **2.58 M** | **2.30 M** | **2.22 M** | 2.08 M |

How to read this table:

- Most of the gain comes from the cheap operand swap, which cuts iterations.
- Removing the data-dependent branch saves a further 0.4–4.5% on the pipeline, most with static not-taken. On the gshare + RAS core, the misprediction rate falls from 24.9% to 11.5%.
- On the single-cycle core, mispredictions cost nothing, so the branchless version is slower because it runs more instructions. This is the expected trade-off of if-conversion, and it is visible directly in the data.
- With the branchless multiply, even static not-taken (2.58 M) beats gshare + RAS running the libgcc multiply (2.61 M) on CoreMark.

Unofficial per-MHz scores (simulated, not certified):

| Core | Dhrystone (DMIPS/MHz) | CoreMark/MHz (libgcc multiply) | CoreMark/MHz (branchless multiply) |
|---|---:|---:|---:|
| Single-cycle | 0.97 | 1.34 | 1.44 |
| gshare + RAS | 0.88 | 1.15 | 1.35 |

## Prior work and what is new here

| Work | Cores | Branch handling | Verification / metrics |
|---|---|---|---|
| Kang & Choi, *basic_RV32s* ([arXiv 2510.15887](https://arxiv.org/abs/2510.15887)) | single-cycle → 5-stage | fixed 2-bit predictor | FPGA + Dhrystone (1.09 DMIPS/MHz). No riscv-tests and no Fmax reported. |
| Kang, *RV-IM100* ([arXiv 2605.01902](https://arxiv.org/abs/2605.01902)) | 10 cores, 5–8 stages, RV32/64, I/IM | same 2-bit predictor in all | Fmax, DMIPS, CoreMark. Lists "only a simple predictor" as a limitation. |
| Miyazaki et al., *RVCoreP* (IEICE 2020, [arXiv 2002.03568](https://arxiv.org/abs/2002.03568)) | optimised 5-stage | large gshare (8K PHT, 512 BTB), pipelined over 2 stages | IPC × Fmax vs VexRiscv. Pipelining the predictor cost accuracy. |
| Typical student cores on GitHub | single-cycle / 5-stage | none or one scheme | "passes tests", rarely with CPI or area |

What this project adds:

- **A controlled comparison.** Five branch-handling schemes run on one pipeline and one benchmark set, with cycle-accurate stall attribution and table-size sweeps.
- **Cost measured, not assumed.** The study reports size (gate equivalents and FPGA resources) and the Fmax penalty, and shows that the Fmax penalty can cancel the IPC gain of a large predictor on an FPGA. This motivates the two-stage predictor of RVCoreP.
- **An RV32I-specific finding.** The dominant source of mispredictions in CoreMark is the software multiply, so a small software change can matter as much as the predictor.
- **Stronger verification** than most comparable projects: the official riscv-tests, random differential testing against an ISS, and mutation checks, all in CI.

## Repository layout

```
rtl/common/        ALU, decoder, register file, load/store + branch compare
rtl/single_cycle/  single-cycle core
rtl/pipeline/      5-stage core + configurable branch predictor
tb/tb_top.v        shared testbench: memory, MMIO, perf counters, trace (Icarus + Verilator)
verif/             Python ISS, random program generator, differential runner
sw/                riscv-tests environment, crt0/libc, benchmark kernels, CoreMark port
synth/             synthesis wrapper
tools/             test runner, benchmark build, study runner, synthesis, plots
results/           figures, CPI tables, raw CSV data (results/data/)
```

## How to run

You need Icarus Verilog, Verilator ≥ 5, a RISC-V GCC (`riscv64-unknown-elf-`), and Python 3 with matplotlib. Yosys and nextpnr-ecp5 are needed for synthesis only. On Ubuntu 24.04:

```bash
sudo apt install iverilog verilator gcc-riscv64-unknown-elf yosys nextpnr-ecp5 python3-matplotlib
bash tools/fetch_third_party.sh  # riscv-tests + CoreMark at pinned commits
make test-single                 # riscv-tests on the single-cycle core
make test-pipe-all               # riscv-tests on the pipeline, all 5 schemes
make diff SEEDS=0:200            # random differential testing vs the ISS
make study                       # all benchmarks x all configurations -> results/data/*.csv
make synth                       # Yosys + nextpnr size / Fmax -> results/data/synth.csv
make plots                       # figures + tables in results/
```

To run one program and inspect it:

```bash
make build/sim_pipe_bp4
vvp -n build/sim_pipe_bp4 +hex=build/bench/coremark.hex +trace=trace.txt +mispred=mp.txt
```

## Limitations and future work

- The memories are ideal: asynchronous read with single-cycle access. A real FPGA build would use synchronous block RAM, which would need a fetch-stage register or an instruction buffer.
- No caches, CSRs or interrupts. ECALL and EBREAK halt the core.
- Fmax is a post-place-and-route estimate for one FPGA family, not measured on a board.
- CoreMark is run for 3 iterations in simulation. It is not a valid certified CoreMark score.
- Next steps:
  - take the 32-bit target check off the redirect path to recover the lost Fmax: for direct branches a tag-matched BTB target is always correct, so only the direction needs checking;
  - add the M extension and re-run the study, which should remove the `__mulsi3` effect;
  - try a tournament predictor;
  - bring up the core on an ECP5 board.

## License

MIT, © 2026 Muhammad Taha Umer.

Third-party test and benchmark sources (riscv-tests, CoreMark) are fetched at build time and are not part of this repository. CoreMark is a trademark of EEMBC, and the CoreMark figures reported here are unofficial.
