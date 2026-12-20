#!/usr/bin/env bash
source env.sh
v=$1
s=$2
d=$3
base=${v}_base
mkdir "$base"
cp "$s"/*.inc "$s"/{wire.h,scalar.o,batch.o,vector.sha256,prune.py,math.o,active.json,layout.json,options} "$base/"
python3 -B engine/facts.py "$base"
bash engine/build.sh "$v" fork47 "$base" vector
bash engine/trials.sh "$d" "$v" facts 1
