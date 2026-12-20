#!/usr/bin/env bash
source env.sh
d=$1
mode=$2
v=$3
export CUDA_VISIBLE_DEVICES=${DEVICES:-${CUDA_VISIBLE_DEVICES:-0}}
mkdir "$d"
(cd publicsrc/task2 && sha256sum -c SHA256SUMS >/dev/null)
sha256sum -c "$v/vector.sha256" >/dev/null
grep -v '/ngspice-47/' "$v/client.sha256"|sha256sum -c >/dev/null
sha256sum devices5/{runner.py,run.sh,base.py,vector.py,frontend.py,model.inc} reuse/common.py sweep/{batch,waves,expand}.py live/compare.py publicsrc/task2/SHA256SUMS "$v"/{client,client.sha256,vector.sha256} >"$d/input.sha256"
python3 -B devices5/runner.py "$d" "$mode" "$v"
