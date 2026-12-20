#!/bin/bash
source env.sh
out=$1
base=$2
old=$3
mkdir "$out"
sha256sum -c "$old/source.sha256" > "$out/check"
sha256sum -c "$base/build.sha256" >> "$out/check"
while read -r digest label; do
  printf '%s  %s/pairs/%s.bin\n' "$digest" "$old" "$label"
done < "$old/pairs.sha256" | sha256sum -c - >> "$out/check"
nvidia-smi -i "$CUDA_VISIBLE_DEVICES" --query-gpu=name,pci.bus_id,driver_version --format=csv > "$out/card"
measure(){
 local tag=$1;shift
 local fn="$out/$c--$tag--$i.log"
 test -z "$(nvidia-smi -i "$CUDA_VISIBLE_DEVICES" --query-compute-apps=pid --format=csv,noheader)" || { echo busy;exit 3; }
 if timeout 180 env PAIRED_RHS="$pairs" RHS_INDEX="$i" CUDSS_DETAILS=1 taskset -c 16-31 "$@" > "$fn" 2>&1;then echo "$fn $(tail -1 "$fn")"
 else echo "FAILED $fn $(tail -2 "$fn")";fi
}
while read -r group c count sha;do
   f="mtx/$c.mtx"
   if [[ ! -s "$f" ]];then f="$MTX_DIR/$c.mtx";fi
   pairs="$old/pairs/$c.bin"
   for ((i=0;i<count;i++));do
      if ((i%2==0));then measure v10 "$old/solver" "$f" 10 auto 0 8 7 static;fi
      measure plus "$base/plus" "$f" 10 auto 0 8 7 static
      if ((i%2));then measure v10 "$old/solver" "$f" 10 auto 0 8 7 static;fi
      measure cu10g env CUDSS_GRAPH=1 "$old/ref10" "$f" keep default
   done
done < "$old/rhs.tsv"
if [[ -f rescue/pairs.sha256 ]];then
   sha256sum -c rescue/pairs.sha256 > "$out/rounded.check"
   i=0
   for c in HTC_336_4438 OPF_10000 power197k ckt11752_dc_1;do
     f="mtx/$c.mtx";pairs="rescue/$c.bin"
     if [[ -s "$pairs" ]];then
       measure roundedplus "$base/plus" "$f" 10 auto 0 8 7 static
       measure roundedcu env CUDSS_GRAPH=1 "$old/ref10" "$f" keep default
       measure roundedir env CUDSS_GRAPH=1 ACC_METHOD=ir "$old/ref10" "$f" keep default
     fi
   done
fi
echo FINISHED
