#!/usr/bin/env bash
set -euo pipefail
cpu=${CKTSO_DIR:?Set CKTSO_DIR}
cuda=${CUDA_HOME:-/usr/local/cuda}
test -f "$cpu/cktso.lic"
if ! test -e cktso.lic; then ln -s "$cpu/cktso.lic" cktso.lic; fi
gcc -O3 -ffp-contract=off -march=native -Wall -c plan.c -o plan.o
flags=(-std=c++17 -O3 -I"$cpu" -L"$cpu" -L. -lcktsogpu -lcktso)
if [[ "${1:-gpu}" == host ]];then
 g++ main.cpp plan.o "${flags[@]}" -ffp-contract=off -o solve-host
else
 "$cuda/bin/nvcc" -arch=sm_90 -DWITH_CUDA -x cu -c main.cpp -std=c++17 -I"$cpu" -O3 -Xptxas=-v -o gpu.o
 "$cuda/bin/nvcc" gpu.o plan.o "${flags[@]}" -o solve
fi
