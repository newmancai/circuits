#!/usr/bin/env bash
set -euo pipefail
source paths.sh
umask 077
for i in 1 2 3; do
 for name in ASIC_100k G2_circuit ASIC_680ks twotone ASIC_100ks add32 rajat13 rajat27 bcircuit rajat26;do
  for s in pardiso fused;do
   log="clean/$s-32-$name-$i.txt"
   if MKL_NUM_THREADS=32 OMP_NUM_THREADS=32 timeout 100 taskset -c "64-95" ./bench "$name.mtx" keep "$s" 32 > "$log" 2>&1;then echo "$log $(tail -1 "$log")";else echo "$log FAILED";tail -3 "$log";fi
  done
 done
done
echo FINISHED
