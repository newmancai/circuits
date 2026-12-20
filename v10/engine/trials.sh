#!/usr/bin/env bash
source env.sh
q=$1
v=$2
mkdir "$q"
(cd publicsrc/task2;sha256sum -c SHA256SUMS >/dev/null)
sha256sum -c "$v/client.sha256" >/dev/null
sha256sum engine/{trials.sh,trials.py} front/{plan.py,run.py,fast.py} reuse/common.py sweep/{batch,expand,waves}.py live/compare.py publicsrc/task2/SHA256SUMS "$v"/{client,new.sha256,client.sha256,engine.sha256} >"$q/input.sha256"
python3 -B engine/trials.py "$@"
