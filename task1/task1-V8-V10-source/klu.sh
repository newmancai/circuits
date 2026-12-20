#!/bin/bash
source env.sh
out=$1
ref=$2
mkdir "$out"
src="$CKTSO_DIR/ngspice-47/src"
if [[ ! -f "$src/maths/KLU/klu.c" && ! -f "$src/maths/KLU/klu_factor.c" ]];then src="$PWD/ngspice-47/src";fi
files=()
for f in "$src"/maths/KLU/*.c;do
 case "$f" in */klusmp.c|*/klu_utils.c) continue;; esac
 files+=("$f")
done
gcc -O3 -fPIC -ffp-contract=off -I"$src/include" -shared "${files[@]}" -lm -o "$out/libngklu.so" > "$out/build.log" 2>&1 || { tail -10 "$out/build.log";exit 2; }
g++ -std=c++17 -O3 -ffp-contract=off -I"$src/include" klu.cpp -L"$out" -lngklu -o "$out/klu" >> "$out/build.log" 2>&1 || { tail -10 "$out/build.log";exit 2; }
export LD_LIBRARY_PATH="$PWD/$out:$LD_LIBRARY_PATH" OMP_NUM_THREADS=1
sha256sum "$out/libngklu.so" "$out/klu" > "$out/hashes"
tar -czf "$out/src.tgz" klu.sh klu.cpp input.inc paired.inc
run(){
 local tag=$1 loops=$2;shift 2
 local f="$MTX_DIR/$c.mtx"
 if [[ ! -f "$f" ]];then f=mtx/$c.mtx;fi
 local fn="$out/$c-$tag.log"
 if timeout 150 env "$@" taskset -c 4 "$out/klu" "$f" "$loops" > "$fn" 2>&1;then echo "$fn $(tail -1 "$fn")"
 else echo "FAIL $fn rc=$? $(tail -2 "$fn")";fi
}
for c in twotone ASIC_100k ASIC_100ks ASIC_680ks G2_circuit add32 rajat13 rajat26 rajat27 bcircuit;do
   run static 7
done
while read -r group c n digest;do
 if grep -q 'PAIRS count' "$ref/physical/$c--pairs--0--static.log";then
    run real 0 PAIRED_RHS="$ref/pairs/$c.bin"
 fi
done < "$ref/rhs.tsv"
date -u
