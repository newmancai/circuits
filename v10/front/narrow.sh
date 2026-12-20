#!/bin/bash
source env.sh
v=$1
d=$2
t=$3
q=$4
python3 -B front/narrow.py "$d"
bash front/build.sh "$v" "$d" "$t"
mkdir "$q"
(cd publicsrc/task2;sha256sum -c SHA256SUMS >/dev/null)
sha256sum -c "$v/client.sha256" >/dev/null
sha256sum front/{plan.py,run.py,narrow.sh,narrow.py,fast.py} reuse/common.py sweep/{batch,expand,waves}.py live/compare.py publicsrc/task2/SHA256SUMS "$v"/{client,new.sha256,client.sha256} "$d"/ngspice-47/src/spicelib/analysis/dctran.c >"$q/input.sha256"
python3 -B front/fast.py "$q" "$v" short 4
