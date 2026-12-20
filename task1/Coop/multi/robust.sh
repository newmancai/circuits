#!/bin/bash
source env.sh
d=$1
mkdir -p "$d"
sha256sum -c x2src.sha256 >/dev/null
for f in branch refine next window robust; do python3 "multi/$f.py" "$d"; done
sha256sum multi/{branch.py,robust.py,robust.sh,window.py,next.py,next.cuh,refine.py,branch.cuh,partition.h,eval.py} x2src.sha256 "$d"/src/* "$d/run.py" > "$d/input.sha256"
function compile_cuda_solver(){
    nvcc -std=c++17 -O3 -arch=sm_90 -lineinfo -DNO_CKTSO -Xcompiler=-fopenmp,-ffp-contract=off -I"$d/src" "$d/src/$1.cu" -L. -lamd810 -lnd810 -lgomp -o "$d/$2" > "$d/build-$2" 2>&1 || { tail -24 "$d/build-$2";return 3; }
    ldd "$d/$2" > "$d/$3"
    if grep -iqE 'libglu|libcudss|libcublas|libcktso|not found' "$d/$3";then return 6;fi
}
compile_cuda_solver cooperate solve solver-libs &
worker=$!
compile_cuda_solver v test libs
wait $worker
sha256sum "$d/solve" "$d/solver-libs" "$d/test" "$d/libs" > "$d/app.sha256"
echo FINISHED
