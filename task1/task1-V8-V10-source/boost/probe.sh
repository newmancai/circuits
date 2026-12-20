#!/bin/bash
source env.sh
out=$1
base=$2
ref=$3
mkdir "$out"
sha256sum -c "$ref/source.sha256" > "$out/check"
sha256sum -c "$base/build.sha256" >> "$out/check"
nvidia-smi -i "$CUDA_VISIBLE_DEVICES" --query-gpu=name,pci.bus_id,driver_version --format=csv > "$out/card"
run(){
 local tag=$1;shift
 local f="mtx/$c.mtx" fn="$out/$c--$tag--$i.log"
 if [[ ! -s "$f" ]];then f="$MTX_DIR/$c.mtx";fi
 test -z "$(nvidia-smi -i "$CUDA_VISIBLE_DEVICES" --query-compute-apps=pid --format=csv,noheader)" || { echo busy;exit 3; }
 local exe="$base/plus"
 if [[ "$tag" == old ]];then exe="$ref/solver";fi
 if timeout 160 env "$@" taskset -c 16-31 "$exe" "$f" 10 auto 0 8 7 static > "$fn" 2>&1;then echo "$fn $(tail -1 "$fn")"
 else echo "FAILED $fn $(tail -2 "$fn")";fi
}
for i in 0 1 2;do
 c=mult_dcop_01
 run zeros PAIRED_RHS="$ref/pairs/$c.bin"
 run without PAIRED_RHS="$ref/pairs/$c.bin" EXACT_ZEROS=0
 c=twotone
 run old
 run main
 run delayoff DEFER_PIVOTS=0
 run compact STORAGE=-1
 run cache CACHE_DIAG=1 FORCE_IR=1
 run uncached CACHE_DIAG=0 FORCE_IR=1
 for q in 1536 1792 2048 2304 2560 3072 3584;do run "s$q" STORAGE="$q";done
done
i=0
for c in ASIC_100k ASIC_100ks ASIC_680ks G2_circuit ASIC_680k;do
 run old
 run main
 run compact STORAGE=-1
 run s2048 STORAGE=2048
 run s3072 STORAGE=3072
done
for c in TSOPF_FS_b39_c7 TSOPF_RS_b39_c19 ckt11752_dc_1 ckt11752_tr_0 mult_dcop_01 hvdc1 rajat26 rajat27 bcircuit HTC_336_4438 OPF_10000 pre2;do
 run main
 run uncached CACHE_DIAG=0
 if [[ "$c" == TSOPF_FS_b39_c7 || "$c" == ckt11752_dc_1 ]];then
    run dual EQUIL=2
    run full PLANS=2
    run scaled EQUIL=2 PLANS=0
 fi
done
echo FINISHED
