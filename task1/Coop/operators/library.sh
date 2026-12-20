#!/bin/bash
source env.sh
d=$1
mkdir -p "$d"
sha256sum -c operators/vendor.sha256
if [[ ! -d opindex/cutlass ]];then mkdir -p opindex;tar -xzf operators/cutlass-headers.tgz -C opindex;fi
nvcc -arch=sm_90 -std=c++17 -O3 --expt-relaxed-constexpr -lineinfo -Iopindex/cutlass/include -c operators/lib.cu -o "$d/lib.o" > "$d/buildcut" 2>&1 || { head -17 "$d/buildcut";exit 3; }
sha256sum operators/vendor.sha256 operators/lib.cu operators/library.sh "$d/lib.o" > "$d/cut.sha256"
echo FINISHED
