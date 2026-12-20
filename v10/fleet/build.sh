#!/bin/bash
source env.sh
d=$1
s=${2:-mixed1}
mkdir "$d"
sha256sum -c "$s/client.sha256" >/dev/null
cp "$s/client" "$d/client"
python3 -B fleet/generate.py "$s" "$d"
nvcc -std=c++17 -O3 -lineinfo -arch=sm_90 --fmad=false -I"$s" -Idevices5 -Xptxas=-v -Xcompiler=-pthread "$d/broker.cu" "$s"/{batch,math,mix}.o -lmvec -o "$d/broker" >"$d/gpu.log" 2>&1 || { tail -20 "$d/gpu.log";exit 4; }
sha256sum "$d"/{client,broker,broker.cu} "$s/client.sha256" fleet/{generate.py,control.inc,fork.inc,wire.inc,build.sh} >"$d/client.sha256"
echo BUILT
