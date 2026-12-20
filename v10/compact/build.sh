#!/usr/bin/env bash
source env.sh
dst=$1
mkdir "$dst"
sha256sum -c x2src.sha256 >/dev/null
for f in branch refine next window robust;do python3 "multi/$f.py" "$dst";done
python3 publicbench/mesh.py "$dst"
python3 compact/graft.py "$dst"
sha256sum compact/{flat.py,stripe.cuh} >"$dst/thin.sha256"
sha256sum multi/{branch.py,robust.py,window.py,next.py,next.cuh,refine.py,branch.cuh,partition.h,eval.py} publicbench/{mesh.py,mesh.h} compact/{compact.cuh,build.sh,graft.py} x2src.sha256 "$dst"/src/* >"$dst/input.sha256"
build_solver(){
 nvcc -std=c++17 -O3 -arch=sm_90 -lineinfo -DNO_CKTSO -Xcompiler=-fopenmp,-ffp-contract=off -I"$dst/src" "$dst/src/$1.cu" -L. -lamd810 -lnd810 -lgomp -o "$dst/$2" >"$dst/build-$2" 2>&1 || { head -18 "$dst/build-$2";return 3; }
 ldd "$dst/$2" >"$dst/$2.libs"
 if grep -iqE 'libglu|libcudss|libcublas|libcktso|not found' "$dst/$2.libs";then return 6;fi
}
build_solver cooperate solve &
j=$!
build_solver v test
wait $j
sha256sum "$dst"/{test,solve,*.libs} > "$dst/app.sha256"
echo FINISHED
