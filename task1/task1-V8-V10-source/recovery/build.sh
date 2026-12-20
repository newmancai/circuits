#!/bin/bash
source env.sh
out=$1
mkdir "$out"
nvcc -std=c++17 -O3 -arch=sm_90 -I. -I"$CKTSO_DIR" -Xcompiler=-fopenmp,-ffp-contract=off -lineinfo recovery/solver.cu -L. -lamd810 -lnd810 -L"$CKTSO_DIR" -lcktso -lgomp -o "$out/recover" > "$out/build.log" 2>&1 || { tail -15 "$out/build.log";exit 4; }
g++ -O3 -ffp-contract=off -std=c++17 -I"$CKTSO_DIR" rounded.cpp -L"$CKTSO_DIR" -lcktso -lquadmath -o "$out/rounded" >> "$out/build.log" 2>&1 || { tail -10 "$out/build.log";exit 4; }
tar -czf "$out/change.tgz" recovery/solver.cu recovery/test.inc recovery/engine.cuh recovery/build.sh recovery/run.sh rounded.cpp
sha256sum "$out/recover" "$out/rounded" > "$out/hashes"
