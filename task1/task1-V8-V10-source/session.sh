#!/bin/bash
source env.sh
out=$1
mkdir "$out"
python3 session.py "$out/session.cu"
nvcc -std=c++17 -O3 -arch=sm_90 -I. -I"$CKTSO_DIR" -Xcompiler=-fopenmp,-ffp-contract=off -lineinfo "$out/session.cu" -L. -lamd810 -lnd810 -L"$CKTSO_DIR" -lcktso -lgomp -o "$out/session"
tar -czf "$out/adapter.tgz" session.py session.sh "$out/session.cu"
a=(add32 rajat13 rajat26 rajat27 bcircuit ASIC_100k ASIC_100ks G2_circuit twotone ASIC_680ks)
side=0
if [[ $(hostname -s) == g0011 ]];then side=1;fi
for rep in 0 1 2;do
  for count in 5 10;do
    files=()
    for ((j=0;j<count;j++));do
      k=$(((j+rep*3)%count))
      if [[ $side == 1 ]];then k=$((count-k-1));fi
      files+=("$MTX_DIR/${a[k]}.mtx")
    done
    test -z "$(nvidia-smi -i "$CUDA_VISIBLE_DEVICES" --query-compute-apps=pid --format=csv,noheader)" || { echo busy;exit 3; }
    taskset -c 48-95 "$out/session" "${files[@]}" > "$out/$count-$rep.log" 2>&1
    echo "$count $rep $(head -1 "$out/$count-$rep.log") $(tail -1 "$out/$count-$rep.log")"
  done
done
date -u
