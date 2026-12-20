#!/usr/bin/env bash
source env.sh
d=$1
v=${2:-align1}
reps=${3:-3}
mkdir "$d"
list=$(python3 - <<'PY'
import os
c=sorted(os.sched_getaffinity(0))
assert len(c)>=16
print(','.join(map(str,c)))
PY
)
for n in 8 1 16 4 2;do
 q="$d/k$n"
 selected=$(cut -d, -f1-"$n" <<<"$list")
 taskset -c "$selected" bash portable/compare100.sh "$q" "$v" stock,share,strict,kf,branch19 "$reps" >"$q.out" 2>&1 || { tail -10 "$q.out"; exit 2; }
 echo "$n cores"
 tail -5 "$q.out"
done
echo FINISHED
