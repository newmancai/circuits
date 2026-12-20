#!/usr/bin/env bash
source env.sh
v=$1
p=$2
export TRUST_STUDY=1
if [[ ! -f "$v/fields.sha256" ]];then bash engine/hybrid.sh "$v" lvec1obj lex1obj fork47;fi
if [[ ! -e "${p}a" ]];then bash portable/compare100.sh "${p}a" "$v" adapt 3 > "${p}a.out" 2>&1;fi
tail -9 "${p}a.out"
for a in permute:758126 local:758126 local:148683 local:216129 local:187645 local:246810;do
 kind=${a%:*}
 export SWEEP_SEED=${a#*:}
 q=${p}${kind}${SWEEP_SEED}
 if [[ ! -e "$q" ]];then
  if ! bash engine/variation.sh "$q" "$v" "$kind" 1 > "$q.out" 2>&1;then tail -3 "$q.out"; continue;fi
 fi
 echo "$q";tail -3 "$q.out"
done
echo COMPLETE
