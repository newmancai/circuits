#!/bin/bash
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
scope=(c432 c499 c880 c1355 c1908 c2670 c3540 c5315 c6288)
n=4
plans=(static fifo cells)
if [[ $1 == reverse ]];then plans=(cells fifo static);fi
for r in 1 2 3; do
  for j in 0 1 2;do
    p=${plans[(j+r-1)%3]}
    taskset -c 32-35 python3 v11/run.py "s$r-$p" "${scope[@]}" --plan "$p" --jobs "$n"
  done
done
taskset -c 32 python3 v11/run.py serial "${scope[@]}" --jobs 1
