#!/bin/bash
source env.sh
out=$1
base=$2
mkdir "$out"
sha256sum -c "$base/source.sha256" > "$out/source.check"
python3 challenge/setup.py "$out"
src="$CKTSO_DIR/ngspice-47/src"
if [[ ! -f "$src/maths/KLU/klu.c" && ! -f "$src/maths/KLU/klu_factor.c" ]];then src="$PWD/ngspice-47/src";fi
files=()
for f in "$src"/maths/KLU/*.c;do
 case "$f" in */klusmp.c|*/klu_utils.c) continue;; esac
 files+=("$f")
done
lib=${DSS_DIR:-$MTX_DIR}/lib10/nvidia/cu13
gcc -O3 -fPIC -ffp-contract=off -I"$src/include" -shared "${files[@]}" -lm -o "$out/libngklu.so"
g++ -std=c++17 -O3 -ffp-contract=off -I. -I"$src/include" "$out/ki.cpp" -L"$out" -lngklu -o "$out/ki"
g++ -std=c++17 -O3 -ffp-contract=off -I. -I"$lib/include" -I"$CUDA_HOME/include" "$out/family.cpp" -L"$lib/lib" -L"$CUDA_HOME/lib64" -l:libcudss.so.1 -lcudart -Wl,-rpath,"$lib/lib:$CUDA_HOME/lib64" -o "$out/family"
tar -czf "$out/src.tgz" challenge/{setup.py,sweep.py,run.sh} klu.cpp "$out"/{family.cpp,ki.cpp}
export LD_LIBRARY_PATH="$PWD/$out:$LD_LIBRARY_PATH"
sha256sum "$base/cpu" "$out"/{ki,family,libngklu.so} > "$out/build.sha256"
python3 challenge/sweep.py "$out" "$base"
date -u
