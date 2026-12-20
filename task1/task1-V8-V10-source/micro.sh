#!/bin/bash
source env.sh
out=$1
ref=$2
mkdir "$out"
sha256sum -c "$ref/source.sha256" > "$out/source.check"
python3 micro.py "$out"
nvcc -std=c++17 -O3 -arch=sm_90 -I. -I"$CKTSO_DIR" -Xcompiler=-fopenmp,-ffp-contract=off -lineinfo "$out/probe.cu" -L. -lamd810 -lnd810 -L"$CKTSO_DIR" -lcktso -lgomp -lcublas -o "$out/probe" > "$out/build.log" 2>&1 || { tail -14 "$out/build.log";exit 4; }
tar -czf "$out/additions.tgz" micro.sh micro.py micro.cuh "$out/probe.cu" "$out/test.inc"
for rep in 0 1 2;do
 for c in twotone ASIC_100k ASIC_100ks ASIC_680ks G2_circuit;do
  f="$out/$c-$rep.log"
  test -z "$(nvidia-smi -i "$CUDA_VISIBLE_DEVICES" --query-compute-apps=pid --format=csv,noheader)" || { echo busy;exit 3; }
  if timeout 100 env ALTERNATE=$rep taskset -c 48-95 "$out/probe" "$MTX_DIR/$c.mtx" 10 auto 0 8 1 static > "$f" 2>&1;then echo "$f $(grep panel_test "$f"|tail -1)"
  else echo "FAIL $f $(tail -2 "$f")";fi
 done
done
date -u
