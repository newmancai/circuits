#!/bin/bash
# Full original 1 ns simulations. Vary the batching policy alone.
set -euo pipefail
export CUDA_VISIBLE_DEVICES=${CUDA_VISIBLE_DEVICES:-2}
export PYTHONDONTWRITEBYTECODE=1
opts=(stock local shared solo ready hold)
if [[ $1 == reverse ]]; then opts=(hold ready solo shared local stock);fi
for r in 1 2 3;do
 for j in 0 1 2 3 4 5;do
   m=${opts[(r+j-1)%6]}
   case $m in
    solo)  arg=(--mode gpu --compact --batch 1);;
    ready) arg=(--mode gpu --compact);;
    hold)  arg=(--mode gpu --compact --wait 60);;
    *)     arg=(--mode "$m" --compact);;
   esac
   taskset -c 20-24 python3 v11/run.py "m$r-$m" c432 c880 c499 c1355 "${arg[@]}"
 done
done
