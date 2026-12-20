#!/bin/bash
source env.sh
export DEPS=${DEPS:-$PWD/archives}
bash dependencies.sh
python3 app/emit.py stream
g++ -I. -Ismall -std=c++17 -O3 -march=native -ffp-contract=off -fopenmp stream/real.cpp -L. -lamd810 -lnd810 -o v10_cpu_solve
if [[ ${1:-both} != cpu ]];then
  nvcc -I. -DNO_CKTSO -std=c++17 -arch=sm_90 -O3 -Xcompiler=-fopenmp,-ffp-contract=off -lineinfo stream/real.cu -L. -lamd810 -lnd810 -lgomp -o v10_gpu_solve
fi
