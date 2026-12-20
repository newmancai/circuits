#!/bin/bash
source env.sh
v=$1
p=$2
export BRANCH_STUDY=${3:-0,1,3,8,13}
seeds=${SEED_LIST:-'758126 148683 216129 187645 246810'}
if [[ "$seeds" == blind ]];then
 seeds=$(python3 -c 'import random;print(*random.Random(20261220).sample(range(1000000,9999999),16))')
fi
bad=0
for s in permute $seeds;do
 if [[ "$s" == permute ]];then kind=permute;export SWEEP_SEED=758126;else kind=local;export SWEEP_SEED="$s";fi
 q=$p$kind$SWEEP_SEED
 if [[ ! -e "$q" ]];then
  bash engine/variation.sh "$q" "$v" "$kind" 1 >"$q.out" 2>&1 || true
 fi
 if ! grep -q '^FINISHED$' "$q.out";then echo "INCOMPLETE $q"; bad=$((bad+1));continue;fi
 echo "$q";tail -6 "$q.out"
done
if ((bad));then echo "$bad INCOMPLETE TABLES";exit 3;fi
echo COMPLETED
