#!/bin/bash
source env.sh
nvcc -std=c++17 -O3 -arch=sm_90 -I"$CKTSO_DIR" -Xcompiler=-fopenmp,-ffp-contract=off -Xptxas=-v -lineinfo solver.cu -L"$CKTSO_DIR" -lcktso -lgomp -o solver
cuobjdump -sass solver > code.sass
grep -c DMMA code.sass || true
