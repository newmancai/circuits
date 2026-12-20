#!/bin/bash
source env.sh
v=$1
key=$2
s=${v}_obj
mkdir "$s"
cp align1_obj/*.inc align1_obj/{wire.h,scalar.o,prune.py,dc.ispc,batch.ispc,active.json,layout.json,options,math.o,aligned.o,rename} "$s/"
python3 -B fieldlab/rewrite.py "$s" "$key"
ic=ext/ispc-v1.30.0-linux/bin/ispc
for a in batch dc;do
 "$ic" --target=avx512spr-x16 --arch=x86-64 --opt=disable-fma --pic --woff -O2 -o "$s/$a.o" "$s/$a.ispc" >"$s/$a.log" 2>&1 || { tail -18 "$s/$a.log";exit 2; }
done
ld -r "$s"/{batch,dc}.o -o "$s/partial.o"
objcopy --redefine-syms="$s/rename" "$s/partial.o" "$s/strict.o"
ld -r lvec1obj/batch.o "$s/strict.o" "$s/aligned.o" -o "$s/batch.o"
sha256sum "$s"/{wire.h,scalar.o,batch.o,batch.ispc,dc.ispc,prune.py,options} "$s"/*.inc fieldlab/{build.sh,rewrite.py,observe.inc,model.py,flags.py,table.inc,calibration.json} >"$s/vector.sha256"
export H2_DC_FORK=1 H2_FALLBACK=1
bash engine/build.sh "$v" fork47 "$s" vector
sha256sum -c "$v/engine.sha256" >/dev/null
echo FIELD_OK
