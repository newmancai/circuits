#!/bin/bash
source env.sh
v=$1
key=$2
src=${3:-field3_obj}
s=${v}_obj
mkdir "$s"
cp "$src"/*.inc "$src"/{wire.h,scalar.o,prune.py,dc.ispc,batch.ispc,active.json,layout.json,options,math.o,aligned.o,rename} "$s/"
ic=ext/ispc-v1.30.0-linux/bin/ispc
flags=(--target=avx512spr-x16 --arch=x86-64 --opt=disable-fma --pic --enable-llvm-intrinsics --woff -O2)
gcc -O2 -march=native -ffp-contract=off vecmath/entries.c align1_obj/{table1,table2}.o -o "$s/table"
"$s/table" >"$s/constants.inc"
python3 -B vecmath/insert.py "$s" "$key"
for a in test batch dc;do
 "$ic" "${flags[@]}" -o "$s/$a.o" "$s/$a.ispc" >"$s/$a.log" 2>&1 || { head -22 "$s/$a.log";exit 2; }
 if [[ $a == test ]];then
  objcopy --redefine-syms="$s/rename" "$s/test.o" "$s/verify.o"
  gcc -std=gnu11 -O3 -march=native -ffp-contract=off -fno-math-errno vecmath/valid.c "$s/verify.o" "$s/aligned.o" -lm -o "$s/valid"
  "$s/valid" >"$s/check.log" || { cat "$s/check.log";exit 3; }
  tail -1 "$s/check.log"
  if [[ $key == check ]];then exit 0;fi
 fi
done
ld -r "$s"/{batch,dc}.o -o "$s/partial.o"
objcopy --redefine-syms="$s/rename" "$s/partial.o" "$s/strict.o"
ld -r lvec1obj/batch.o "$s/strict.o" "$s/aligned.o" -o "$s/batch.o"
nm -S "$s/strict.o" |grep -E 'T exact(TR|DC)$'
sha256sum "$s"/{wire.h,scalar.o,batch.o,batch.ispc,dc.ispc,prune.py,options} "$s"/*.inc vecmath/{build.sh,insert.py,direct.inc,entries.c,valid.c} >"$s/vector.sha256"
echo VECTOR_OK
