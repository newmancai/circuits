#!/usr/bin/env bash
source env.sh
dst=$1
key=$2
src=${3:-field3_obj}
s=${dst}_obj
mkdir "$s"
cp "$src"/*.inc "$src"/{wire.h,scalar.o,prune.py,dc.ispc,batch.ispc,active.json,layout.json,options,math.o,aligned.o,rename,batch.o} "$s/"
python3 -B lanes/inject.py "$s" "$key"
if [[ $key == trace ]];then
 ic=ext/ispc-v1.30.0-linux/bin/ispc
 for a in batch dc;do
  "$ic" --target=avx512spr-x16 --arch=x86-64 --opt=disable-fma --pic --woff -O2 -o "$s/$a.o" "$s/$a.ispc" >"$s/$a.log" 2>&1 || { head -18 "$s/$a.log";exit 2; }
 done
 ld -r "$s"/{batch,dc}.o -o "$s/partial.o"
 objcopy --redefine-syms="$s/rename" "$s/partial.o" "$s/strict.o"
 ld -r lvec1obj/batch.o "$s/strict.o" "$s/aligned.o" -o "$s/batch.o"
fi
sha256sum "$s"/{wire.h,scalar.o,batch.o,batch.ispc,dc.ispc,prune.py,options} "$s"/*.inc lanes/{build.sh,inject.py,mark.inc,observe.inc} >"$s/vector.sha256"
if [[ $key == trace ]];then
 H2_DC_FORK=1 H2_FALLBACK=1 bash engine/build.sh "$dst" fork47 "$s" vector
else
 sha256sum lanes/choices.json >>"$s/vector.sha256"
 bash planlab/build.sh "$dst" plain+tri "$s"
fi
echo LANES_OK
