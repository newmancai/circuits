#!/bin/bash
source env.sh
out=$1
base=$2
old=$3
mkdir "$out"
sha256sum -c "$old/source.sha256" > "$out/check"
sha256sum -c "$base/build.sha256" >> "$out/check"
nvidia-smi -i "$CUDA_VISIBLE_DEVICES" --query-gpu=name,pci.bus_id,driver_version --format=csv > "$out/card"
run(){
 local tag=$1;shift
 local f="mtx/$c.mtx" fn="$out/$c--$tag--$i.log"
 if [[ ! -s "$f" ]];then f="$MTX_DIR/$c.mtx";fi
 test -z "$(nvidia-smi -i "$CUDA_VISIBLE_DEVICES" --query-compute-apps=pid --format=csv,noheader)" || { echo busy;exit 3; }
 local exe="$base/plus"
 if [[ "$tag" == old ]];then exe="$old/solver";fi
 if timeout 120 env "$@" taskset -c 16-31 "$exe" "$f" 10 auto 0 8 7 static > "$fn" 2>&1;then echo "$fn $(tail -1 "$fn")"
 else echo "FAILED $fn $(tail -2 "$fn")";fi
}
for i in 0 1 2;do
  c=twotone
  run old
  run base
  run pair PAIR_PANEL=1
  run pairall PAIR_PANEL=2
  run c4 CHAIN=4
  run c8 CHAIN=8
  run both4 PAIR_PANEL=2 CHAIN=4
  run both8 PAIR_PANEL=2 CHAIN=8
  run rec OWNER=3
done
i=0
for c in ASIC_100k ASIC_100ks ASIC_680ks G2_circuit ASIC_680k;do
  run old
  run base
  run c4 CHAIN=4
  run c8 CHAIN=8
  run pairall PAIR_PANEL=2
  run both4 PAIR_PANEL=2 CHAIN=4
  run both8 PAIR_PANEL=2 CHAIN=8
done
for c in TSOPF_FS_b39_c7 TSOPF_RS_b39_c19 ckt11752_dc_1 ckt11752_tr_0 mult_dcop_01 hvdc1 rajat26 rajat27 bcircuit HTC_336_4438 OPF_10000;do
  run base
  run broad PLANS=2
done
echo FINISHED
