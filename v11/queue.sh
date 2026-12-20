#!/bin/bash
set -euo pipefail
export CUDA_VISIBLE_DEVICES=${CUDA_VISIBLE_DEVICES:-4}
export PYTHONDONTWRITEBYTECODE=1
modes=(static fifo cells gstatic gfifo gcells)
if [[ $1 == reverse ]]; then modes=(gcells gfifo gstatic cells fifo static);fi
for r in 1 2 3;do
 for j in 0 1 2 3 4 5;do
   m=${modes[(r+j-1)%6]}
   arg=(--jobs 4)
   if [[ $m == g* ]]; then arg=(--mode gpu --compact --jobs 3);fi
   taskset -c 52-55 python3 v11/run.py "q$r-$m" c432 c499 c880 c1355 c1908 c2670 --plan "${m#g}" "${arg[@]}"
 done
done
