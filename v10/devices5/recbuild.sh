#!/usr/bin/env bash
source env.sh
v=$1
t=${2:-vmos3}
d=${3:-sim47}
mkdir "$v"
cp "$t"/{wire.h,step.cuh,batch.o,scalar.o,layout.json,batch.ispc,scalar.c,vector.sha256,options,prune.py,active.json} "$v"/
cp "$t"/*.inc "$v"/
if [[ -f "$t/math.o" ]];then cp "$t"/{math.o,vecmath.c} "$v"/;fi
python3 -B devices5/recover.py "$v"
bash devices5/link.sh "$v" "$d"
sha256sum devices5/{recover.py,recbuild.sh} "$v"/{mos5.inc,b4v5ld.c,prune.py} >>"$v/client.sha256"
echo FINISHED
