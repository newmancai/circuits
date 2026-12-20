#!/bin/bash
# Separate jobs after the primary measurements. All times in these
# diagnostics stay separate from the first blind evaluation.
source env.sh
ref=$1
side=${2:-0}
if [[ $side == 0 ]];then profile=core;ctl=execution;res=hard;re=structure
else profile=other;ctl=order;res=order;re=lib;fi
run(){
 local stem=$1;shift
 echo "BEGIN $stem $(date -u)"
 if bash "$@" > "$stem.out" 2>&1;then echo "OK $stem";else echo "ERROR $stem";tail -6 "$stem.out";fi
}
run session session.sh session
run traces profile_final.sh traces "$ref" "$profile"
run rescuebuild recovery/build.sh rescue
if [[ -x rescue/recover && -x rescue/rounded ]];then run rescue recovery/run.sh rescue "$ref" "$res";fi
run reorder reorder.sh reorder "$ref" "$re"
run controls controls.sh controls "$ref" "$ctl"
if [[ $side == 0 ]];then run klucheck klu.sh klucheck "$ref";fi
echo FINISHED
date -u
