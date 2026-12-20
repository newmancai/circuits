#!/bin/bash
source env.sh
out=$1
base=$2
mkdir "$out"
sha256sum -c "$base/source.sha256" > "$out/check"
python3 trajectories/adapt.py "$out"
src="$CKTSO_DIR/ngspice-47/src"
if [[ ! -f "$src/maths/KLU/klu.c" && ! -f "$src/maths/KLU/klu_factor.c" ]];then src="$PWD/ngspice-47/src";fi
files=()
for f in "$src"/maths/KLU/*.c;do
 case "$f" in */klusmp.c|*/klu_utils.c) continue;; esac
 files+=("$f")
done
lib=${DSS_DIR:-$MTX_DIR}/lib10/nvidia/cu13
gcc -O3 -fPIC -ffp-contract=off -I"$src/include" -shared "${files[@]}" -lm -o "$out/libngklu.so"
g++ -std=c++17 -O3 -ffp-contract=off -I"$src/include" "$out/k.cpp" -L"$out" -lngklu -o "$out/k"
g++ -std=c++17 -O3 -ffp-contract=off -I. -I"$CKTSO_DIR" "$out/ck.cpp" -L"$CKTSO_DIR" -lcktso -o "$out/ck"
g++ -std=c++17 -O3 -ffp-contract=off -I. -I"$lib/include" -I"$CUDA_HOME/include" "$out/d.cpp" -L"$lib/lib" -L"$CUDA_HOME/lib64" -l:libcudss.so.1 -lcudart -Wl,-rpath,"$lib/lib:$CUDA_HOME/lib64" -o "$out/d"
nvcc -std=c++17 -O3 -arch=sm_90 -I. -I"$CKTSO_DIR" -Xcompiler=-fopenmp,-ffp-contract=off -lineinfo "$out/v.cu" -L. -lamd810 -lnd810 -L"$CKTSO_DIR" -lcktso -lgomp -o "$out/v"
tar -czf "$out/src.tgz" trajectories/adapt.py trajectories/load.inc trajectories/run.sh trajectories/index.csv "$out"/{ck.cpp,k.cpp,d.cpp,v.cu}
export LD_LIBRARY_PATH="$PWD/$out:$LD_LIBRARY_PATH"
sha256sum "$out"/{k,ck,v,d,libngklu.so} > "$out/build.sha256"
run(){
 local key=$1;shift
 local fn="$out/$c--$key--$rep.log"
 if timeout 110 "$@" > "$fn" 2>&1 && grep -q '^COMPLETE ' "$fn";then echo "$fn OK"
 else echo "FAIL $fn $(tail -2 "$fn")";fi
}
for rep in 0 1 2;do
 for c in adder ro17 c432;do
    f="$out/$c.frames"
    test -z "$(nvidia-smi -i "$CUDA_VISIBLE_DEVICES" --query-compute-apps=pid --format=csv,noheader)" || { echo busy;exit 3; }
    if ((rep%2==0));then run v10 taskset -c 48-95 "$out/v" "$f" 10 auto 0 8 7 static;fi
    run cu10g env CUDSS_GRAPH=1 CUDSS_DETAILS=1 taskset -c 48-95 "$out/d" "$f" keep default
    run cu10 env CUDSS_DETAILS=1 taskset -c 48-95 "$out/d" "$f" keep default
    if ((rep%2==1));then run v10 taskset -c 48-95 "$out/v" "$f" 10 auto 0 8 7 static;fi
    run klu taskset -c 4 "$out/k" "$f" 7
    run ck1 env OMP_NUM_THREADS=1 taskset -c 4 "$out/ck" "$f" 1 split
    run ck8 env OMP_NUM_THREADS=8 OMP_PROC_BIND=close OMP_PLACES=cores taskset -c 0-7 "$out/ck" "$f" 8 split
    run ck1f env OMP_NUM_THREADS=1 taskset -c 4 "$out/ck" "$f" 1 fused
 done
done
date -u
