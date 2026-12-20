#!/bin/bash
source env.sh
d=$1
mkdir "$d"
(cd publicsrc/task2 && sha256sum -c SHA256SUMS >/dev/null)
export NG_BASE=${NG_BASE:-fork47/orig}
sha256sum front/diagnose.{py,sh} reuse/common.py sweep/{batch,expand,waves}.py live/compare.py "$NG_BASE" publicsrc/task2/SHA256SUMS >"$d/input.sha256"
python3 -B front/diagnose.py "$d"
