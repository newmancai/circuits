#!/bin/bash
source env.sh
dst=${1:-vnative}
src=${2:-vdirect_obj}
s=${dst}_obj
mkdir "$s"
cp "$src"/*.inc "$src"/{wire.h,scalar.o,prune.py,dc.ispc,batch.ispc,test.ispc,active.json,layout.json,options,math.o,aligned.o,rename} "$s/"
python3 -B packet/make.py "$s"
ic=ext/ispc-v1.30.0-linux/bin/ispc
for a in test batch dc;do
 "$ic" --target=avx512spr-x8 --arch=x86-64 --opt=disable-fma --pic --enable-llvm-intrinsics --woff -O2 -o "$s/$a.o" "$s/$a.ispc" >"$s/$a.log" 2>&1 || { head -20 "$s/$a.log";exit 2; }
 if [[ $a == test ]];then
  objcopy --redefine-syms="$s/rename" "$s/test.o" "$s/verify.o"
  gcc -std=gnu11 -O3 -march=native -ffp-contract=off -fno-math-errno -I"$s" -DTEST vecmath/valid.c packet/half.c "$s/verify.o" "$s/aligned.o" -lm -o "$s/valid"
  "$s/valid" >"$s/check.log" || { cat "$s/check.log";exit 3; }
  tail -1 "$s/check.log"
 fi
done
gcc -std=gnu11 -O3 -march=native -ffp-contract=off -I"$s" -c packet/half.c -o "$s/wrap.o"
ld -r "$s"/{batch,dc,wrap}.o -o "$s/partial.o"
objcopy --redefine-syms="$s/rename" "$s/partial.o" "$s/strict.o"
ld -r lvec1obj/batch.o "$s/strict.o" "$s/aligned.o" -o "$s/batch.o"
sha256sum "$s"/{wire.h,scalar.o,batch.o,batch.ispc,dc.ispc,prune.py,options} "$s"/*.inc packet/{build.sh,make.py,half.c} >"$s/vector.sha256"
echo PACKET_OK
