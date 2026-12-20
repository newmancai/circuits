#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
export CUDA_HOME="${CUDA_HOME:-/usr/local/cuda}" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
sed '/if(strcmp(argv\[3\],"default"))/i #include "options.inc"' bench.cpp > extra.cpp
grep 'include "options.inc"' extra.cpp
path="$PWD/lib08/nvidia/cu13"
g++ -O3 -ffp-contract=off -std=c++17 -I"$CUDA_HOME/include" -I"$path/include" extra.cpp -L"$path/lib" -L"$CUDA_HOME/lib64" -l:libcudss.so.0 -lcudart -Wl,-rpath,"$path/lib:$CUDA_HOME/lib64" -o extra
run(){
 log="logs/08-$1-keep-$2-$3.log"
 if ACC_METHOD="$2" timeout 90 ./extra "$1.mtx" keep default > "$log" 2>&1;then echo "$log PASS";else echo "$log FAIL";tail -2 "$log";fi
}
for n in ASIC_100k G2_circuit ASIC_680ks rajat13 rajat27 rajat26 twotone add32 bcircuit ASIC_100ks;do run "$n" match 1;done
for n in ASIC_100k ASIC_680ks rajat13 rajat27 rajat26 twotone;do
 run "$n" eps 1
 if ! grep -q ^PASS "logs/08-$n-keep-match-1.log";then run "$n" matchir 1;fi
done
for n in ASIC_100k G2_circuit;do for i in 2 3;do run "$n" match "$i";done;done
echo DONE
