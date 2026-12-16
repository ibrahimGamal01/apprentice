#!/usr/bin/env python3
"""Per-resource capacity: how many concurrent runs fit, which resource limits, and what a target needs.

Usage examples:
  python3 tools/capacity.py --per-run gpu_mem=6,cpu=2,ram=3 --host gpu_mem=96,cpu=32,ram=128
  python3 tools/capacity.py --per-run gpu_mem=6,cpu=2,ram=3 --host gpu_mem=96,cpu=32,ram=128 \
      --reserve cpu=2,ram=8 --duration 40 --arrivals-per-min 20
  python3 tools/capacity.py --per-run gpu_mem=6,cpu=2 --host gpu_mem=96,cpu=32 --target-concurrency 30

Units are whatever you pass, as long as per-run and host use the same unit per resource.
"""
import argparse
import math


def parse(s: str) -> dict:
    out = {}
    for part in filter(None, (s or "").split(",")):
        k, v = part.split("=")
        out[k.strip()] = float(v)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--per-run", required=True, help="demand of one run at peak, e.g. gpu_mem=6,cpu=2,ram=3")
    ap.add_argument("--host", required=True, help="capacity of one host, same keys")
    ap.add_argument("--reserve", default="", help="capacity held back per host for the OS and services")
    ap.add_argument("--duration", type=float, help="seconds one run lasts")
    ap.add_argument("--arrivals-per-min", type=float, help="steady arrival rate of new runs")
    ap.add_argument("--target-concurrency", type=float, help="concurrent runs the design must hold")
    a = ap.parse_args()
    run, host, res = parse(a.per_run), parse(a.host), parse(a.reserve)
    fits = {}
    print("per resource (usable host capacity / one run's demand):")
    for k, d in run.items():
        if k not in host:
            raise SystemExit(f"host is missing resource {k}")
        usable = host[k] - res.get(k, 0)
        fits[k] = math.floor(usable / d) if d else math.inf
        print(f"  {k}: ({host[k]:g} - {res.get(k, 0):g}) / {d:g} = {usable / d:.2f} -> {fits[k]} runs")
    per_host = min(fits.values())
    limits = [k for k, v in fits.items() if v == per_host]
    print(f"max concurrent runs per host: {per_host} (limited by {' and '.join(limits)})")
    # A peak target and an average from arrivals answer different questions, so size both when both are given.
    needs = []
    if a.target_concurrency:
        needs.append(("peak target", a.target_concurrency))
    if a.duration and a.arrivals_per_min:
        lam = a.arrivals_per_min / 60
        avg_need = lam * a.duration
        print(f"Little's law: concurrency = arrival rate x duration = {lam:.4f}/s x {a.duration:g}s = {avg_need:.2f} runs in flight on average")
        if per_host:
            print(f"throughput ceiling per host: {per_host} / {a.duration:g}s = {per_host / a.duration * 60:.1f} runs per minute")
        needs.append(("average from arrivals", avg_need))
    for label, need in needs:
        hosts = math.ceil(need / per_host) if per_host else math.inf
        print(f"{label}: hosts for {need:g} concurrent runs = ceil({need:g} / {per_host}) = {hosts}")
        for k, d in run.items():
            print(f"  {k} needed: {need:g} x {d:g} = {need * d:g}")
    print("note: averages hide bursts; size a queue or extra headroom for peaks and say which.")


if __name__ == "__main__":
    main()
