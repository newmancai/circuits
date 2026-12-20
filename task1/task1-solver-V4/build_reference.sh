#!/usr/bin/env bash
set -euo pipefail
here=$PWD
cuda=${CUDA_HOME:-/usr/local/cuda}
sha08=c203d28a015f3184dbcd13581cad03c06a7ce4501692794f2a8b70fc56a376c9
sha10=eabe9dbbc0181b73d2cd36685a0bdfd9f088e8aa11b975519a4553e972240a15
dir=${1:?Directory containing dss08.whl and dss10.whl}
mkdir -p mtx
sed '/if(strcmp(argv\[3\],"default"))/i #include "options.inc"' reference.cpp > ref08.cpp
grep -q options.inc ref08.cpp
build(){
 local v=$1 sha=$2 src=$3 soname=$4 bin=$5 whl="$dir/dss$1.whl"
 echo "$sha  $whl" | sha256sum -c -
 python3 -m zipfile -e "$whl" "lib$v"
 local lib="$here/lib$v/nvidia/cu13"
 g++ -O3 -ffp-contract=off -std=c++17 -I"$cuda/include" -I"$lib/include" "$src" -L"$lib/lib" -L"$cuda/lib64" -l:"$soname" -lcudart -Wl,-rpath,"$lib/lib:$cuda/lib64" -o "mtx/$bin"
}
build 08 "$sha08" ref08.cpp libcudss.so.0 extra
build 10 "$sha10" reference.cpp libcudss.so.1 bench10
