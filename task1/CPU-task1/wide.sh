#!/usr/bin/env bash
set -euo pipefail
umask 077
source paths.sh
mkdir -p clean parallel
cases=(ASIC_100k G2_circuit ASIC_680ks twotone ASIC_100ks add32 rajat13 rajat27 bcircuit rajat26)
for i in 1 2 3;do
 for name in "${cases[@]}"; do
   for p in 16 32;do
    log="clean/ckt-$p-$name-$i.txt"
    if OMP_NUM_THREADS=$p MKL_NUM_THREADS=$p timeout 90 taskset -c "64-$((63+p))" ./bench "$name.mtx" keep ckt "$p" > "$log" 2>&1;then
      echo "$log $(tail -1 "$log")"
    else echo "$log FAIL"; tail -3 "$log";fi
   done
 done
done
for name in "${cases[@]}";do
 log="parallel/$name.jsonl"
 if timeout 150 python3 parallel.py "$name" ckt > "$log" 2> "$log.err";then echo "$log PASS";else echo "$log FAIL"; tail -3 "$log.err";fi
done
echo FINISHED
