#!/bin/bash
source env.sh
out=$1
ref=$2
mkdir "$out"
sha256sum -c "$ref/source.sha256" > "$out/source.check"
sha256sum -c "$ref/binaries.sha256" >> "$out/source.check"
python3 boost/generate.py "$out"
libs=(-L. -lamd810 -lnd810 -L"$CKTSO_DIR" -lcktso -lgomp)
flags=(-I"$out" -I. -Idelta -Iboost -I"$CKTSO_DIR" -std=c++17 -O3)
g++ -x c++ -DINSPECT -ffp-contract=off -fopenmp "${flags[@]}" "$out/v.cu" "${libs[@]}" -o "$out/inspect"
nvcc -arch=sm_90 "${flags[@]}" -Xcompiler=-fopenmp,-ffp-contract=off -lineinfo -Xptxas=-v "$out/v.cu" "${libs[@]}" -o "$out/plus" > "$out/build.log" 2>&1 || { head -18 "$out/build.log";exit 4; }
tar -czf "$out/src.tgz" delta/{choice.h,contract.h,prediction.h,chain.cuh,pairs.inc,generate.py} boost/{generate.py,fix.cuh,build.sh} recovery/{engine.cuh,solver.cu,test.inc} "$out"/{planner.h,kernels.cuh,choice.h,engine.cuh,panel_v10.cuh,input.inc,test.inc,v.cu}
sha256sum "$out"/{inspect,plus} > "$out/build.sha256"
echo BUILT
