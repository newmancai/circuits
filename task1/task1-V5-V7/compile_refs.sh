#!/bin/bash
source env.sh
base=${DSS_DIR:-$MTX_DIR}
sed '/if(strcmp(argv\[3\],"default"))/i #include "options.inc"' reference.cpp > ref08.cpp
grep -q options.inc ref08.cpp
for v in 08 10;do
 if [[ $v == 08 ]];then src=ref08.cpp;soname=libcudss.so.0;else src=reference.cpp;soname=libcudss.so.1;fi
 lib=$base/lib$v/nvidia/cu13
 g++ -std=c++17 -O3 -ffp-contract=off -I"$lib/include" -I"$CUDA_HOME/include" "$src" -L"$lib/lib" -L"$CUDA_HOME/lib64" -l:"$soname" -lcudart -Wl,-rpath,"$lib/lib:$CUDA_HOME/lib64" -o "ref$v"
done
