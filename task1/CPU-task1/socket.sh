#!/usr/bin/env bash
set -euo pipefail
umask 077
source paths.sh
mkdir -p socket
for script in separate.log wide.log; do
  until grep -q '^FINISHED' "$script";do sleep 3;done
done
echo "isolated physical CPU 0 to 47"
uptime
for i in 1 2 3;do
 for n in ASIC_100k G2_circuit ASIC_680ks twotone ASIC_100ks add32 rajat13 rajat27 bcircuit rajat26;do
   log="socket/ckt-48-$n-$i.txt"
   if OMP_NUM_THREADS=48 MKL_NUM_THREADS=48 timeout 100 taskset -c 0-47 ./bench "$n.mtx" keep ckt 48 > "$log" 2>&1;then echo "$log $(tail -1 "$log")";else echo "$log FAILED";tail -3 "$log";fi
 done
done
echo FINISHED
