#!/usr/bin/env bash
set -euo pipefail
umask 077
source env.sh
export PYTHONDONTWRITEBYTECODE=1
out=$1
shift
python3 -B nextsp/gpu.py "$out"
for src in "$@"; do
    nvcc -O3 --fmad=false -std=c++17 -arch=sm_90 --prec-div=true --prec-sqrt=true \
        -Xptxas=-v -I"$out" -Inextsp -Xcompiler=-pthread -lineinfo \
        "nextsp/$src.cu" -o "$out/$src" >"$out/$src.build" 2>&1 || {
            grep -E 'error|Error|fatal' "$out/$src.build" |head -14
            exit 1
        }
    grep -E 'stack frame|spills|Used [0-9]+ registers' "$out/$src.build" | head -12 || :
done
