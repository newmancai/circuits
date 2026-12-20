#!/bin/bash
source env.sh
d=$1
v=${2:-cohort1}
mkdir "$d"
export STUDY_COHORT=1
for k in 758126 148683 216129 187645 246810;do
 for mode in permute local clone25 clone50 clone66;do
  name="$d/$mode$k"
  SWEEP_SEED=$k bash engine/variation.sh "$name" "$v" "$mode" 1 >"$name.out" 2>&1 || { tail -15 "$name.out";exit 2; }
  echo "$mode $k";tail -5 "$name.out"
 done
done
echo VERIFIED
