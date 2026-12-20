#!/usr/bin/env bash
source env.sh
d=$1
v=$2
export CUDA_VISIBLE_DEVICES=${DEVICES:-${CUDA_VISIBLE_DEVICES:-0}}
mkdir "$d"
(cd publicsrc/task2;sha256sum -c SHA256SUMS >/dev/null)
sha256sum -c "$v/client.sha256" >/dev/null
sha256sum mix/{bench.py,bench.sh} devices5/{scheduler.py,broker.cu,multibox.h,mbclient.inc} reuse/common.py sweep/{batch,waves,expand}.py live/compare.py publicsrc/task2/SHA256SUMS "$v"/{client,broker,client.sha256} >"$d/input.sha256"
python3 -B mix/bench.py "$@"
