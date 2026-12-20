#!/bin/bash
source env.sh
d=$1
mkdir "$d"
(cd publicsrc/task2;sha256sum --quiet -c SHA256SUMS)
files=(planlab/*.{py,sh,inc,json} portable/compare100.py publicsrc/task2/SHA256SUMS fork47/orig)
for p in cohort1 field3 plan{A..V};do
 if [[ -f $p/client.sha256 ]]; then
  sha256sum --quiet -c "$p/client.sha256"
  files+=("$p/client")
 fi
done
sha256sum "${files[@]}" >"$d/input.sha256"
ulimit -c 0
python3 -B planlab/compare.py "$@"
