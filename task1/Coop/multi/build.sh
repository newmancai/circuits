#!/bin/bash
source env.sh
d=$1
kind=$2
mkdir -p "$d"
sha256sum -c x2src.sha256 >/dev/null
python3 multi/graft.py "$d" "$kind"
sha256sum multi/{graft.py,build.sh} x2src.sha256 "$d"/src/* > "$d/input.sha256"
nvcc -std=c++17 -O3 -arch=sm_90 -lineinfo -DNO_CKTSO -Xcompiler=-fopenmp,-ffp-contract=off -I"$d/src" "$d/src/v.cu" -L. -lamd810 -lnd810 -lgomp -o "$d/test" > "$d/build" 2>&1 || { tail -30 "$d/build";exit 3; }
ldd "$d/test" > "$d/libs"
sha256sum "$d/test" "$d/libs" > "$d/app.sha256"
if grep -iqE 'libglu|libcudss|libcublas|libcktso|not found' "$d/libs";then exit 6;fi
if [[ "$kind" == peer ]];then
 export CUDA_VISIBLE_DEVICES=4,5,6,7
 [[ -z "$(nvidia-smi -i "$CUDA_VISIBLE_DEVICES" --query-compute-apps=pid --format=csv,noheader)" ]] || { echo busy;exit 6; }
 for c in ASIC_100k G2_circuit;do
    f=$(head -1 "opindex/$c.sha256"|awk '{print $2}')
    for p in 1 2 4;do
       PEERS=$p DUMP_PLAN="$d/plan" DUMP_PERM="$d/pq" "$d/test" "$f" 10 auto 0 8 5 static > "$d/$c.$p.log" 2>&1 || { tail -8 "$d/$c.$p.log";exit 4; }
       cmp "$d/plan" "opindex/$c.nodes";cmp "$d/pq" "opindex/$c.pq"
       echo "$c $p" "$(grep '^peers ' "$d/$c.$p.log")" "$(tail -1 "$d/$c.$p.log")"
    done
 done
fi
echo FINISHED
