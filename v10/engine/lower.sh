#!/bin/bash
source env.sh
v=$1
t=$2
opt=$3
src=${4:-fork47}
s=${v}obj
mkdir "$s"
cp "$t"/*.inc "$t"/{wire.h,scalar.o,prune.py,dc.ispc,batch.ispc,active.json,layout.json,options} "$s/"
if [[ -e "$t/math.o" ]];then cp "$t/math.o" "$s/";fi
python3 -B engine/delay.py "$s" "$src"
python3 -B engine/lower.py "$s" "$opt"
ic=ext/ispc-v1.30.0-linux/bin/ispc
for a in batch dc;do
 "$ic" --target=avx512spr-x16 --arch=x86-64 --opt=disable-fma --pic --woff -O2 -o "$s/$a.o" "$s/$a.ispc" >"$s/$a.log" 2>&1 || { head -12 "$s/$a.log";exit 3; }
done
mv "$s/batch.o" "$s/tran.o"
ld -r "$s/tran.o" "$s/dc.o" -o "$s/batch.o"
sha256sum "$s"/{wire.h,batch.ispc,dc.ispc,scalar.o,batch.o,prune.py,layout.json,active.json,options} "$s"/*.inc engine/{lower.sh,lower.py,delay.py} > "$s/vector.sha256"
bash engine/build.sh "$v" "$src" "$s" vector
sha256sum "$src"/ngspice-47/src/spicelib/devices/bsim4v5/{b4v5cvtest,b4v5ask}.c > "$v/fields.sha256"
echo FINISHED
