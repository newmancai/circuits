#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export CUDA_HOME="${CUDA_HOME:-/usr/local/cuda}"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
if [ -e logs ];then echo 'Use a fresh copy per job to keep logs separate.';exit 1;fi
bash run.sh
bash extra.sh
for i in 2 3;do
 for m in G2_circuit ASIC_100k rajat13 add32 rajat27 bcircuit rajat26 twotone ASIC_100ks ASIC_680ks;do
    timeout 60 ./bench10 "$m.mtx" keep default > "logs/10-$m-keep-default-$i.log" 2>&1 || echo "$m error"
 done
done
for i in 2 3; do
 for m in rajat13 add32 rajat27 bcircuit rajat26 twotone ASIC_100ks ASIC_680ks; do
    ACC_METHOD=match timeout 60 ./extra "$m.mtx" keep default > "logs/08-$m-keep-match-$i.log" 2>&1 || echo "$m error"
 done
done
for m in ASIC_100k twotone; do
 for o in amd nd; do
    ACC_METHOD=match timeout 80 ./extra "$m.mtx" keep "$o" > "logs/08-$m-keep-match_$o-1.log" 2>&1 || echo "$m $o error"
 done
done
