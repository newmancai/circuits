#!/bin/bash
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
export CUDA_VISIBLE_DEVICES=${CUDA_VISIBLE_DEVICES:-0}
function full {
    taskset -c 36-45 python3 v11/run.py "$@" all --plan cells
}
# Reorder by the input instance count. Start the long DC solve immediately.
for r in 1 2;do
 if [[ $r == "$1" ]]; then
   full "f$r-cpu" --jobs 10
   full "f$r-gpu" --mode gpu --jobs 9 --compact
 else
   full "f$r-gpu" --mode gpu --jobs 9 --compact
   full "f$r-cpu" --jobs 10
 fi
done
