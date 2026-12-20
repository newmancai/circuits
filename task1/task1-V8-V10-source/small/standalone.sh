#!/bin/bash
source env.sh
bash dependencies.sh
exe=${1:-v10_host}
g++ -std=c++17 -march=native -O3 -ffp-contract=off -fopenmp -I. small/small.cpp -L. -lamd810 -lnd810 -o "$exe"
ldd "$exe"
if ldd "$exe" | grep -Eiq 'cktso|cudss|libglu'; then echo "unexpected dependency" >&2; exit 4; fi
