#!/usr/bin/env bash
source env.sh
d=$1
mode=$2
v=$3
mkdir "$d"
(cd publicsrc/task2 && sha256sum -c SHA256SUMS >/dev/null)
for f in "$v"/{new,client}.sha256;do sha256sum -c "$f" >/dev/null;done
sha256sum front/{plan.py,compile.sh,compile.py,run.sh,run.py,bind.inc,master.inc,build.sh} sweep/{expand,waves,batch}.py reuse/common.py live/compare.py "$v"/{client,client.sha256,new.sha256} publicsrc/task2/SHA256SUMS >"$d/input.sha256"
python3 -B front/run.py "$d" "$mode" "$v"
