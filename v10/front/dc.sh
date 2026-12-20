#!/usr/bin/env bash
source env.sh
v=$1
p=$2
w=$3
s=${v}_base
mkdir "$s"
for f in "$p"/*.inc "$p"/{wire.h,batch.ispc,scalar.o,batch.o,math.o,prune.py,layout.json,active.json,options};do
 if [[ -f "$f" ]];then cp "$f" "$s/";fi
done
# Only the exact 8-wide path needs the common recovery declarations added.
if [[ "$p" == vmos4 ]];then python3 -B devices5/recover.py "$s";fi
python3 -B devices5/dc.py "$s" "$w" vmos3
ic=ext/ispc-v1.30.0-linux/bin/ispc
"$ic" --target=avx512spr-x"$w" --arch=x86-64 --opt=disable-fma --pic --woff -O2 -o "$s/dc.o" "$s/dc.ispc" >"$s/ispc.log" 2>&1 || { head -10 "$s/ispc.log";exit 3; }
mv "$s/batch.o" "$s/tran.o"
ld -r "$s/tran.o" "$s/dc.o" -o "$s/batch.o"
sha256sum "$s"/{wire.h,batch.ispc,dc.ispc,scalar.o,batch.o,prune.py,layout.json,active.json,options} "$s"/*.inc devices5/dc.py front/dc.sh > "$s/vector.sha256"
bash front/build.sh "$v" fork47 "$s"
bash front/profiles.sh "$v"trials boot "$v"
