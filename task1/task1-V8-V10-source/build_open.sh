#!/bin/bash
# Standalone V10 solver. No CKTSO headers, license or binaries required.
source env.sh
bash dependencies.sh
nvcc -std=c++17 -O3 -arch=sm_90 -DNO_CKTSO -Xcompiler=-fopenmp,-ffp-contract=off -Xptxas=-v -lineinfo solver.cu -L. -lamd810 -lnd810 -lgomp -o v10_open
ldd v10_open
if ldd v10_open | grep -Eiq 'cktso|cudss|libglu';then echo "unexpected dependency" >&2; exit 4;fi
