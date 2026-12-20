#!/usr/bin/env bash
source env.sh
v=$1
mkdir "$v"
cp vmos5/{batch.ispc,batch.o,math.o,step.cuh,wire.h,scalar.o,options,vector.sha256,layout.json,prune.py,active.json} "$v/"
cp vmos5/*.inc "$v/"
cp devices5/remote.py "$v/remote.py"
python3 -B mix/generate.py "$v"
ic=ext/ispc-v1.30.0-linux/bin/ispc
"$ic" --target=avx512spr-x8 --arch=x86-64 --opt=disable-fma --pic --woff -O2 -h "$v/mix.h" -o "$v/mix.o" "$v/mix.ispc" >"$v/ispc.log" 2>&1 || { head -14 "$v/ispc.log";exit 2; }
grep 'void mix8' "$v/mix.h"
nvcc -std=c++17 -O3 -lineinfo -arch=sm_90 --fmad=false -I"$v" -Idevices5 -Xptxas=-v -Xcompiler=-pthread "$v/broker.cu" "$v"/{batch,math,mix}.o -lmvec -o "$v/broker" >"$v/gpu.log" 2>&1 || { tail -16 "$v/gpu.log";exit 4; }
cp vmos5/client "$v/client"
sha256sum "$v"/{client,broker,mix.o,broker.cu,mix.ispc} mix/{build.sh,generate.py,group.inc} >"$v/client.sha256"
echo FINISHED
