#!/usr/bin/env bash
source env.sh
v=$1
d=$2
s=$3
m=$4
if [[ ! -f "$s/batch.o" ]];then bash engine/objects.sh "$s" "$m";fi
python3 -B front/narrow.py "$d"
python3 -B engine/hook.py "$d"
bash front/build.sh "$v" "$d" "$s"
sha256sum "$v/client" "$v/new.sha256" "$v/client.sha256" "$s/vector.sha256" engine/{build.sh,observe.inc,hook.py} "$d"/ngspice-47/src/{maths/KLU/klusmp.c,spicelib/analysis/cktop.c,spicelib/analysis/dctran.c} >"$v/engine.sha256"
if [[ -d study ]];then sha256sum study/*.inc >> "$v/engine.sha256";fi
echo FINISHED
