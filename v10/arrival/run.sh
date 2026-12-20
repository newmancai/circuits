#!/usr/bin/env bash
source env.sh
d=$1
mkdir "$d"
(cd publicsrc/task2;sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c arrival1/client.sha256
files=(arrival/*.{sh,py} arrival1/client portable/compare100.py devices5/scheduler.py front/run.py sweep/batch.py fork47/orig publicsrc/task2/SHA256SUMS)
if [[ ${3:-full} != cpu ]]; then files+=(fleet1/{broker,client});fi
sha256sum "${files[@]}" >"$d/input.sha256"
python3 -B arrival/run.py "$@"
