#!/usr/bin/env bash
source env.sh
src=vdirect_obj
s=${1:-polar_obj}
mkdir "$s"
cp "$src"/*.inc "$src"/{wire.h,scalar.o,prune.py,dc.ispc,batch.ispc,active.json,layout.json,options,math.o,aligned.o,rename} "$s/"
python3 -B polar/generate.py "$s"
ic=ext/ispc-v1.30.0-linux/bin/ispc
for a in batchneg batchpos dcneg dcpos;do
 "$ic" --target=avx512spr-x16 --arch=x86-64 --opt=disable-fma --pic --enable-llvm-intrinsics --woff -O2 -o "$s/$a.o" "$s/$a.ispc" >"$s/$a.log" 2>&1 || { head -20 "$s/$a.log";exit 2; }
done
gcc -std=gnu11 -O3 -march=native -ffp-contract=off -I"$s" -c polar/bind.c -o "$s/wrap.o"
objcopy --redefine-sym exactTR=generalexactTR --redefine-sym exactDC=generalexactDC "$src/strict.o" "$s/generic.o"
ld -r "$s"/{batchneg,batchpos,dcneg,dcpos,wrap,generic}.o -o "$s/partial.o"
objcopy --redefine-syms="$s/rename" "$s/partial.o" "$s/strict.o"
ld -r lvec1obj/batch.o "$s/strict.o" "$s/aligned.o" -o "$s/batch.o"
sha256sum "$s"/{wire.h,scalar.o,batch.o,prune.py,options} "$s"/*.{ispc,inc} polar/{build.sh,generate.py,bind.c,classes.json} >"$s/vector.sha256"
echo POLAR_OK
