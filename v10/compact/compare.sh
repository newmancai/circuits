#!/usr/bin/env bash
source env.sh
d=$1
v=$2
export CUDA_VISIBLE_DEVICES=${DEVICES:-${CUDA_VISIBLE_DEVICES:-0}}
mkdir "$d"
(cd publicsrc/task1;sha256sum -c SHA256SUMS >/dev/null)
for f in pubklu/ready.sha256 branch5/app.sha256 "$v"/app.sha256;do sha256sum -c "$f" >/dev/null;done
sha256sum compact/{compare.py,compare.sh} publicsrc/task1/SHA256SUMS "$v"/{app,input,thin}.sha256 pubklu/ready.sha256 >"$d/input.sha256"
python3 -B compact/compare.py "$@"
