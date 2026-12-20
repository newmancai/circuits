#!/usr/bin/env bash
source env.sh
s=$1
m=$2
mkdir "$s"
export VOPT=slim
if [[ $m == vector ]];then export VOPT=slimvec;fi
python3 -B devices5/base.py "$s"
python3 -B devices5/vector.py "$s"
python3 -B devices5/tune.py "$s"
python3 -B devices5/recover.py "$s"
python3 -B engine/wide.py "$s" packed
python3 -B devices5/dc.py "$s" 16 "$s"
ic=ext/ispc-v1.30.0-linux/bin/ispc
gcc -std=gnu11 -fPIC -O3 -march=native -ffp-contract=off -fno-math-errno -c "$s/scalar.c" -o "$s/scalar.o"
if [[ -e $s/vecmath.c ]];then gcc -O3 -fPIC -march=native -c "$s/vecmath.c" -o "$s/math.o";fi
for a in batch dc;do
 "$ic" --target=avx512spr-x16 --arch=x86-64 --opt=disable-fma --pic --woff -O2 -o "$s/$a.o" "$s/$a.ispc" >"$s/$a.log" 2>&1 || { head -12 "$s/$a.log";exit 3; }
done
mv "$s/batch.o" "$s/tran.o"
ld -r "$s/tran.o" "$s/dc.o" -o "$s/batch.o"
sha256sum "$s"/{wire.h,batch.ispc,dc.ispc,scalar.c,scalar.o,batch.o,prune.py,layout.json,active.json,options} "$s"/*.inc devices5/{base,vector,tune,recover,wide,dc,prune}.py engine/{objects.sh,wide.py} >"$s/vector.sha256"
echo FINISHED
