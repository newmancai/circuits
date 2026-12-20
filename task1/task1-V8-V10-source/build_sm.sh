#!/bin/bash
source env.sh
libs=(-L. -lamd810 -lnd810 -L"$CKTSO_DIR" -lcktso -lgomp)
nvcc -std=c++17 -O3 -arch=sm_90 -DTRACE_SM -I"$CKTSO_DIR" -Xcompiler=-fopenmp,-ffp-contract=off -Xptxas=-v -lineinfo solver.cu "${libs[@]}" -o sampled
