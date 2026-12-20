#!/bin/bash
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
export CUDA_VISIBLE_DEVICES=${CUDA_VISIBLE_DEVICES:-1}
nine=(c432 c499 c880 c1355 c1908 c2670 c3540 c5315 c6288)
# Same five physical cores. One lane runs the GPU broker when enabled.
run() { taskset -c "${V11_CPUS:-8-12}" python3 v11/run.py "$@"; }
modes=(solo compact greedy stock)
if [[ $1 == reverse ]]; then modes=(stock greedy compact solo);fi
for r in 1 2 3;do
 for j in 0 1 2 3; do
    m=${modes[(j+r-1)%4]}
    case $m in
     solo)    opts=(--mode gpu --batch 1);;
     greedy)  opts=(--mode gpu);;
     compact) opts=(--mode gpu --compact);;
     stock)   opts=(--mode stock --jobs 5);;
    esac
    run "b$r-$m" "${nine[@]}" --plan cells "${opts[@]}"
 done
done
