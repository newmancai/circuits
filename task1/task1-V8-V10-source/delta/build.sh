#!/bin/bash
source env.sh
out=$1
ref=$2
mkdir "$out"
sha256sum -c "$ref/source.sha256" > "$out/source.check"
python3 delta/generate.py "$out"
g++ -std=c++17 -I. -O3 delta/tests.cpp -o "$out/test"
"$out/test" > "$out/test.log" 2> "$out/test.result" || { cat "$out/test.result";exit 7; }
libs=(-L. -lamd810 -lnd810 -L"$CKTSO_DIR" -lcktso -lgomp)
flags=(-I"$out" -I. -Idelta -I"$CKTSO_DIR" -std=c++17 -O3)
g++ -ffp-contract=off -fopenmp "${flags[@]}" "$out/cpu.cpp" -L"$CKTSO_DIR" -lcktso -o "$out/cpu"
g++ -x c++ -DINSPECT -ffp-contract=off -fopenmp "${flags[@]}" "$out/v.cu" "${libs[@]}" -o "$out/inspect"
lib=${DSS_DIR:-$MTX_DIR}/lib10/nvidia/cu13
g++ -std=c++17 -O3 -ffp-contract=off -I. -I"$lib/include" -I"$CUDA_HOME/include" "$out/reference.cpp" -L"$lib/lib" -L"$CUDA_HOME/lib64" -l:libcudss.so.1 -lcudart -Wl,-rpath,"$lib/lib:$CUDA_HOME/lib64" -o "$out/d"
nvcc -arch=sm_90 "${flags[@]}" -Xcompiler=-fopenmp,-ffp-contract=off -lineinfo -Xptxas=-v "$out/v.cu" "${libs[@]}" -o "$out/plus" > "$out/build.log" 2>&1 || { head -18 "$out/build.log";exit 4; }
tar -czf "$out/src.tgz" delta/{choice.h,contract.h,prediction.h,tests.cpp,chain.cuh,pairs.inc,generate.py,build.sh} recovery/{engine.cuh,solver.cu,test.inc} "$out"/{engine.cuh,panel_v10.cuh,input.inc,test.inc,v.cu,cpu.cpp,reference.cpp}
sha256sum "$out"/{inspect,plus,cpu,d} > "$out/build.sha256"
cat "$out/test.result"
echo BUILT
