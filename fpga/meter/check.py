#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Re-simulate a ULX3S hardware log and demand bit-exact agreement.

usage (from the repo root):  python3 fpga/meter/check.py <log> [<log> ...] [-j N]

Every SIG line in a log is one hardware measurement (code, log2n, CRC-32 of
the uo_out byte stream, counters). The same meter_core + the unchanged DUT
RTL are simulated in iverilog for the same (code, log2n) and every field
must match. Exit status 0 only if all of them do.
"""
import os, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SRCS = [os.path.join(HERE, "tb_meter.sv"), os.path.join(HERE, "meter_core.sv"),
        os.path.join(ROOT, "src", "project.sv"), os.path.join(ROOT, "src", "cordic.sv")]


def main():
    args, jobs = [], os.cpu_count() or 1
    it = iter(sys.argv[1:])
    for a in it:
        if a == "-j":
            jobs = int(next(it))
        else:
            args.append(a)
    hw = {}
    for log in args:
        for line in open(log):
            if line.startswith("SIG"):
                p = line.split()
                hw[(int(p[2]), int(p[1]))] = line.strip()
    if not hw:
        sys.exit("no SIG lines in " + " ".join(args))

    with tempfile.TemporaryDirectory() as tmp:
        vvp = os.path.join(tmp, "tb_meter.vvp")
        subprocess.run(["iverilog", "-g2012", "-o", vvp] + SRCS, check=True)

        def sim(key):
            n, code = key
            out = subprocess.run(["vvp", "-n", vvp, f"+lo={code}", f"+hi={code}",
                                  f"+log2n={n}"], capture_output=True, text=True,
                                 check=True).stdout
            return key, next(l.strip() for l in out.splitlines() if l.startswith("SIG"))

        with ThreadPoolExecutor(jobs) as pool:
            sim_out = dict(pool.map(sim, sorted(hw)))

    bad = [k for k in sorted(hw) if hw[k] != sim_out[k]]
    for k in bad:
        print("MISMATCH\n  hw  " + hw[k] + "\n  sim " + sim_out[k])
    print(f"{len(hw) - len(bad)}/{len(hw)} hardware signatures bit-exact against RTL simulation")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
