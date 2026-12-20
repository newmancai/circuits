#!/usr/bin/env bash
set -euo pipefail
source paths.sh
common=(g++ -std=c++17 -O3 -ffp-contract=off -I. -Ingspice-47/src/include -Ivendor/usr/include cpu.cpp -L. -L"$v" -lngklu -lcktso -l:libmkl_rt.so.2 -lm -ldl -pthread)
"${common[@]}" -o bench
"${common[@]}" -DHAVE_MUMPS -l:libdmumps_seq-5.6.so -o mumps
ldd bench > link.txt;ldd mumps >> link.txt
