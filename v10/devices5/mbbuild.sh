#!/usr/bin/env bash
source env.sh
v=$1
template=${2:-vmos3}
ng=${3:-sim47}
mkdir "$v"
cp "$template"/{wire.h,step.cuh,batch.o,scalar.o,layout.json,batch.ispc,scalar.c,vector.sha256,options} "$v"/
cp "$template"/*.inc "$v"/
for f in math.o prune.py vecmath.c active.json;do
 if [[ -f "$template/$f" ]];then cp "$template/$f" "$v/";fi
done
cp devices5/remote.py "$v/remote.py"
bash devices5/link.sh "$v" "$ng"
link=("$v/batch.o")
if [[ -f "$v/math.o" ]];then link+=("$v/math.o" -lmvec);fi
nvcc -std=c++17 -O3 -lineinfo -arch=sm_90 --fmad=false -I"$v" -Idevices5 -Xptxas=-v -Xcompiler=-pthread -gencode arch=compute_90,code=sm_90 devices5/broker.cu "${link[@]}" -o "$v/broker" >"$v/gpu.log" 2>&1 || { head -14 "$v/gpu.log";exit 4; }
sha256sum devices5/{multibox.h,mbclient.inc,broker.cu,remote.py,mbbuild.sh,scheduler.py} "$v"/{broker,mos5.inc,b4v5ld.c} >>"$v/client.sha256"
grep -E 'Compiling|Used .*registers|spill' "$v/gpu.log"|tail -12
echo FINISHED
