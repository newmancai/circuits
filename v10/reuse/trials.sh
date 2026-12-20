#!/usr/bin/env bash
source env.sh
d=$1
mkdir -p "$d"
(cd publicsrc/task2;sha256sum -c SHA256SUMS >/dev/null)
sha256sum -c rec47/client.sha256 >/dev/null
sha256sum reuse/{common.py,trials.sh} sweep/{batch,waves,expand}.py live/compare.py publicsrc/task2/SHA256SUMS rec47/client.sha256 > "$d/input.sha256"
python3 -B reuse/common.py "$d" "$2"
