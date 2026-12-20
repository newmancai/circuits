#!/bin/bash
source env.sh
d=$1
mode=$2
v=$3
mkdir "$d"
(cd publicsrc/task2;sha256sum -c SHA256SUMS >/dev/null)
sha256sum -c "$v/client.sha256" >/dev/null
sha256sum front/{plan.py,run.py,profiles.sh,profiles.py} reuse/common.py sweep/{batch,expand,waves}.py live/compare.py publicsrc/task2/SHA256SUMS "$v"/{client,new.sha256,client.sha256} fsnap1/client vmos6/client >"$d/input.sha256"
python3 -B front/profiles.py "$d" "$mode" "$v"
