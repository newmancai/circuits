#!/bin/bash
source env.sh
out=$1
ref=$2
mkdir "$out"
sha256sum -c "$ref/source.sha256" > "$out/check"
sha256sum -c "$ref/binaries.sha256" >> "$out/check"
extra=(delta/{choice.h,contract.h,prediction.h,chain.cuh,pairs.inc,generate.py,tests.cpp} boost/{generate.py,fix.cuh,final.sh,seal.py,evaluate.py} recovery/{engine.cuh,solver.cu,test.inc} challenge/setup.py klu.cpp external/{cohorts.txt,inventory.csv,get.py})
sha256sum "${extra[@]}" > "$out/input.sha256"
python3 boost/seal.py "$out"
flags=(-I. -Idelta -Iboost -I"$CKTSO_DIR" -std=c++17 -O3)
libs=(-L. -lamd810 -lnd810 -L"$CKTSO_DIR" -lcktso -lgomp)
g++ -std=c++17 -I. -O3 delta/tests.cpp -o "$out/test"
"$out/test" > "$out/test.log" 2> "$out/test.result" || { cat "$out/test.result";exit 7; }
g++ -x c++ -DINSPECT -ffp-contract=off -fopenmp "${flags[@]}" "$out/v.cu" "${libs[@]}" -o "$out/inspect"
g++ -ffp-contract=off -fopenmp "${flags[@]}" "$out/cpu.cpp" -L"$CKTSO_DIR" -lcktso -o "$out/cpu"
lib=${DSS_DIR:-$MTX_DIR}/lib10/nvidia/cu13
g++ -std=c++17 -O3 -ffp-contract=off -I. -I"$lib/include" -I"$CUDA_HOME/include" "$out/family.cpp" -L"$lib/lib" -L"$CUDA_HOME/lib64" -l:libcudss.so.1 -lcudart -Wl,-rpath,"$lib/lib:$CUDA_HOME/lib64" -o "$out/family"
nvcc -arch=sm_90 "${flags[@]}" -Xcompiler=-fopenmp,-ffp-contract=off -lineinfo -Xptxas=-v "$out/v.cu" "${libs[@]}" -o "$out/plus" > "$out/build.log" 2>&1 || { head -18 "$out/build.log";exit 4; }
nvcc -arch=sm_90 "${flags[@]}" -Xcompiler=-fopenmp,-ffp-contract=off -lineinfo "$out/v10wide.cu" "${libs[@]}" -o "$out/wide" > "$out/wide.log" 2>&1 || { head -18 "$out/wide.log";exit 4; }
tar -czf "$out/src.tgz" "${extra[@]}" "$out"/{planner.h,kernels.cuh,choice.h,engine.cuh,panel_v10.cuh,input.inc,test.inc,v.cu,cpu.cpp,family.cpp,v10wide.cu,frozen_test.inc}
sha256sum "$out"/{inspect,plus,wide,cpu,family} > "$out/build.sha256"
cuobjdump -sass "$out/plus" |sha256sum > "$out/sass.sha256"
cat "$out/test.result"
echo BUILT
