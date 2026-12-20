"""Reproduce one V11 equal-core comparison with NGSPICE 47's original ISCAS-85 decks."""
import argparse
import csv
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BUDGET = {6: 4, 9: 5, 10: 10}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--circuits", type=int, choices=BUDGET, default=6)
    parser.add_argument("--reps", type=int, default=1)
    parser.add_argument("--reverse", action="store_true", help="run the GPU group first in odd rounds")
    args = parser.parse_args()
    if sys.platform != "linux" or not __debug__:
        parser.error("use Linux and Python without -O")
    if args.reps < 1:
        parser.error("use at least one repetition")
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT / "v11"))
    from run import base, path
    from audit import audit

    names = base[:args.circuits]
    for binary in ("orig", "client-compact", "service-compact"):
        if not os.access(ROOT / "work" / binary, os.X_OK):
            parser.error(f"missing work/{binary}, run make gpu")
    if not all(path(name).is_file() for name in names):
        parser.error("expected the NGSPICE 47 example decks under work/ngspice-47")
    cores = BUDGET[args.circuits]
    allowed = sorted(os.sched_getaffinity(0))
    if len(allowed) < cores:
        parser.error(f"this comparison needs {cores} CPU cores")
    os.sched_setaffinity(0, allowed[:cores])
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-")
    out = Path(tempfile.mkdtemp(prefix="pair-" + stamp, dir="work"))
    meta = dict(vars(args), cpu_ids=allowed[:cores], inputs=names, python=platform.python_version(),
                cuda_visible_devices=os.environ.get("CUDA_VISIBLE_DEVICES"))
    print("Output", out, "CPUs", meta["cpu_ids"], flush=True)
    (out / "settings.json").write_text(json.dumps(meta, indent=2) + "\n")
    labels = []
    for rep in range(args.reps):
        order = ["stock", "gpu"]
        if bool(rep % 2) != args.reverse:
            order.reverse()
        for mode in order:
            label = f"{out.name}-{rep+1}-{mode}"
            labels.append(label)
            cmd = [sys.executable, "-B", "v11/run.py", label, *names, "--mode", mode,
                   "--plan", "cells", "--jobs", str(cores - (mode == "gpu"))]
            if mode == "gpu":
                cmd.append("--compact")
            subprocess.run(cmd, check=True)
    ref = next(label for label in labels if label.endswith("-stock"))
    audit(ref, labels, out)
    with (out / "batches.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    if len(rows) != len(labels):
        sys.exit("incomplete batch records")
    for row in rows:
        if (int(row["tasks"]) != len(names) or int(row["grid"]) != len(names)
                or not 0 <= float(row["max_V"]) < .001
                or (row["mode"] == "stock" and int(row["exact"]) != len(names))
                or (row["mode"] == "gpu" and not 0 < int(row["rows"]) == float(row["eval"]))):
            sys.exit("validation failed for " + row["label"])
    stock, gpu = [median(float(r["wall"]) for r in rows if r["mode"] == k) for k in ("stock", "gpu")]
    peak = max(float(r["max_V"]) for r in rows)
    print(f"PASS  CPU {stock:.3f} s  GPU {gpu:.3f} s  ratio {stock/gpu:.3f}x  peak {peak:.4g} V")
    print("Tables", out, "logs and waveforms", Path("work/runs") / (out.name + "-*"))


if __name__ == "__main__":
    main()
