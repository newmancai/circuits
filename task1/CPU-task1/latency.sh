#!/usr/bin/env bash
set -euo pipefail
umask 077
source paths.sh
mkdir -p lat
run(){
 local s="$1" p="$2" name="$3" i="$4" first="$5" bin=bench
 if [[ $s == mumps ]];then bin=mumps;fi
 local log="lat/$s-$p-$name-$i.txt"
 export MKL_NUM_THREADS="$p" OMP_NUM_THREADS="$p"
 if timeout 375 taskset -c "$first-$((first+p-1))" "./$bin" "$name.mtx" keep "$s" "$p" > "$log" 2>&1;then
    echo "$log $(tail -1 "$log")"
 else
    echo "$log FAILED";tail -4 "$log"
 fi
}
for i in 1 2 3;do
 for cfg in pardiso:32 klu:35 mumps:38; do
  (
    for n in ASIC_680ks twotone G2_circuit ASIC_100k ASIC_100ks rajat26 rajat13 rajat27 bcircuit add32;do
      run "${cfg%:*}" 1 "$n" "$i" "$(( ${cfg#*:}+i-1 ))"
    done
  ) &
 done
done
(
 for i in 1 2 3;do
  for n in ASIC_680ks twotone G2_circuit ASIC_100k ASIC_100ks rajat26 rajat13 rajat27 bcircuit add32;do run pardiso 8 "$n" "$i" 24;done
 done
) &
(
 for i in 1 2 3;do
  for n in ASIC_100k G2_circuit ASIC_680ks twotone ASIC_100ks add32 rajat13 rajat27 bcircuit rajat26;do
   for s in ckt fused;do
    for w in 1 8;do run "$s" "$w" "$n" "$i" 16;done
   done
  done
 done
) &
wait
echo FINISHED
