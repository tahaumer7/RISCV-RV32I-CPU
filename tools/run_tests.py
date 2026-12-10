#!/usr/bin/env python3
"""Run a list of program images on a simulator and report PASS/FAIL per test."""
import argparse, shlex, subprocess, sys, os

ap = argparse.ArgumentParser()
ap.add_argument("--sim", required=True, help="simulator command, e.g. 'vvp -n build/sim_single'")
ap.add_argument("--extra", default="", help="extra plusargs")
ap.add_argument("hex", nargs="+")
a = ap.parse_args()

fails = 0
for h in a.hex:
    cmd = shlex.split(a.sim) + [f"+hex={h}"] + shlex.split(a.extra)
    out = subprocess.run(cmd, capture_output=True, text=True).stdout
    res = next((l for l in out.splitlines() if l.startswith("RESULT")), "RESULT NONE")
    ok = res.startswith("RESULT PASS")
    fails += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {os.path.basename(h)[:-4]:8s} {res[7:]}")
print(f"\n{len(a.hex) - fails}/{len(a.hex)} tests passed")
sys.exit(1 if fails else 0)
