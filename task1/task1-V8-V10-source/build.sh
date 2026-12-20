#!/bin/bash
source env.sh
bash dependencies.sh
libs=(-L. -lamd810 -lnd810 -L"$CKTSO_DIR" -lcktso -lgomp)
g++ -std=c++17 -O3 -ffp-contract=off -fopenmp -I"$CKTSO_DIR" cpu.cpp -L"$CKTSO_DIR" -lcktso -o cpu
g++ -x c++ -DINSPECT -std=c++17 -O3 -ffp-contract=off -fopenmp -I"$CKTSO_DIR" solver.cu "${libs[@]}" -o inspect
nvcc -std=c++17 -O3 -arch=sm_90 -I"$CKTSO_DIR" -Xcompiler=-fopenmp,-ffp-contract=off -Xptxas=-v -lineinfo solver.cu "${libs[@]}" -o solver
cuobjdump -sass solver > code.sass
grep -c DMMA code.sass || true
