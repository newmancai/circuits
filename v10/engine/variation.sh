#!/bin/bash
source env.sh
d=$1
v=$2
mkdir "$d"
(cd publicsrc/task2;sha256sum -c SHA256SUMS >/dev/null)
sha256sum -c "$v/client.sha256" >/dev/null
sha256sum engine/{variation.sh,variation.py} front/{plan.py,run.py,fast.py} reuse/common.py sweep/{batch,expand,waves}.py live/compare.py publicsrc/task2/SHA256SUMS "${NG_BASE:-fork47/orig}" "$v"/{client,new.sha256,client.sha256,engine.sha256} >"$d/input.sha256"
python3 -B engine/variation.py "$@"
