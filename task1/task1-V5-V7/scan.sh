#!/bin/bash
source env.sh
g++ -x c++ -DINSPECT -O3 -ffp-contract=off -std=c++17 -fopenmp -I"$CKTSO_DIR" solver.cu -L"$CKTSO_DIR" -lcktso -o scan
for c in ASIC_100k ASIC_100ks ASIC_680ks G2_circuit twotone;do
 for v in 5 6; do ./scan "$MTX_DIR/$c.mtx" $v 0 2048 48;done
done
