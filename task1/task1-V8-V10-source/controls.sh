#!/bin/bash
# On frozen binaries. No CPU or GPU time from the diagnostic inspector is
# credited as part of an accelerated production result.
source env.sh
out=$1
base=$2
scope=${3:-both}
mkdir "$out"
sha256sum -c "$base/source.sha256" > "$out/source.check"
sha256sum "$base/solver" "$base/inspect" > "$out/binhash"
idle(){
 test -z "$(nvidia-smi -i "$CUDA_VISIBLE_DEVICES" --query-compute-apps=pid --format=csv,noheader)" || { echo busy;exit 3; }
}
run(){
  local tag=$1 order=$2 tail=$3
  shift 3
  local fn="$out/$c--$tag--$rep.log" f="$MTX_DIR/$c.mtx"
  idle
  if timeout 150 env "$@" taskset -c 48-95 "$base/solver" "$f" 10 "$order" "$tail" 8 7 static > "$fn" 2>&1;then
    echo "$fn $(tail -1 "$fn")"
  else echo "FAIL $fn $(tail -3 "$fn")";fi
}
c=twotone
if [[ $scope == both || $scope == execution ]];then
 for rep in 0 1 2;do
    run auto auto 0
    run eager auto 0 NO_GRAPH=1
    run indirect auto 0 INDIRECT=1
    run oldback auto 0 OLD_SINGLE_BACK=1
    run wmma auto 0 OLD_UPDATE=1
    run ordinary auto 0 ATOMIC_ONLY=0
    run ungrouped auto 0 GROUP=0
    run noowner auto 0 OWNER=0
    run norect auto 0 NO_RECT=1
    run oldpanel auto 0 OLD_PANEL=1
    run nocheck auto 0 NO_CHECK=1
    run ir auto 0 FORCE_IR=1
    run pageable auto 0 PAGEABLE=1
    run reference7 auto 0 OLD_SINGLE_BACK=1 OLD_UPDATE=1 OWNER=0 NO_RECT=1 GROUP=0
    run nosearch auto 0 PORTFOLIO=0
    run forced5 auto 0 ALT=5
 done
fi
if [[ $scope == both || $scope == order ]];then
 for rep in 0 1 2;do
   for p in amd metis scc sccnd unpeeled red rednd;do
     run "$p" "$p" 1280
   done
   run ck-red red 1280 MATCHING=ck
   run ck-scc scc 1280 MATCHING=ck
   run auto auto 0
   for t in 0 512 1024 1536 2048 3072 4024;do run "tail$t" red "$t" ALT=5;done
 done
 rep=0
 run identity red 1280 MATCHING=identity
 run unchecked red 1280 QUOTA=0
 run ck-unchecked red 1280 MATCHING=ck QUOTA=0
 run ck-nd-unsafe sccnd 1280 MATCHING=ck NO_CHECK=1
 run ck-nd-checked sccnd 1280 MATCHING=ck
 for k in 0 1 2 3 4;do run "kind$k" red 1280 KIND=$k;done
 for c in ASIC_100k ASIC_100ks ASIC_680ks G2_circuit;do
   run auto auto 0
   for p in frozen6 frozen9 amd red rednd;do run "$p" "$p" 1280;done
 done
fi
date -u
