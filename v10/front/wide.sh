#!/usr/bin/env bash
source env.sh
v=$1
p=$2
s=${v}objects
d=$3
mkdir "$s"
cp vmos6/{wire.h,scalar.c,batch.ispc,prune.py,layout.json,options,vecmath.c,active.json} "$s"/
cp vmos6/*.inc "$s"/
python3 -B devices5/wide.py "$s" "$p"
ic=ext/ispc-v1.30.0-linux/bin/ispc
gcc -std=gnu11 -fPIC -O3 -march=native -ffp-contract=off -fno-math-errno -c "$s/scalar.c" -o "$s/scalar.o"
gcc -O3 -fPIC -march=native -c "$s/vecmath.c" -o "$s/math.o"
"$ic" --target=avx512spr-x16 --arch=x86-64 --opt=disable-fma --pic --woff -O2 -o "$s/batch.o" "$s/batch.ispc" >"$s/ispc.log" 2>&1 || { head -12 "$s/ispc.log";exit 3; }
objdump -d "$s/batch.o" |grep -c zmm
sha256sum "$s"/{wire.h,batch.ispc,scalar.c,batch.o,scalar.o,vecmath.c,math.o,prune.py,layout.json,active.json,options} "$s"/*.inc devices5/wide.py front/wide.sh > "$s/vector.sha256"
bash front/build.sh "$v" fork47 "$s"
bash front/run.sh "$d" probe "$v"
