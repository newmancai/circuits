#!/usr/bin/env bash
source env.sh
d=$1
mkdir "$d"
b=${2:-planDump}
sha256sum --quiet -c "$b/client.sha256"
(cd publicsrc/task2;sha256sum --quiet -c SHA256SUMS)
sha256sum planlab/{dump.inc,build.sh,attach.py,dump.sh} "$b/client" >"$d/input.sha256"
python3 -B portable/compare100.py "$d" "$b" stock,kf 1
python3 -B planlab/layouts.py "$d"
