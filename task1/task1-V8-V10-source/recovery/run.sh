#!/bin/bash
# Post-freeze diagnostic suite. No substitutions into the original table.
source env.sh
out=$1
ref=$2
section=${3:-both}
run(){
 local tag=$1 opt=$2 tail=$3
 shift 3
 local f="mtx/$c.mtx" fn="$out/$c--$tag--$opt.log"
 if [[ ! -s "$f" ]];then f="$MTX_DIR/$c.mtx";fi
 test -z "$(nvidia-smi -i "$CUDA_VISIBLE_DEVICES" --query-compute-apps=pid --format=csv,noheader)" || { echo busy;exit 3; }
 if timeout 200 env "$@" taskset -c 48-95 "$out/recover" "$f" 10 "$opt" "$tail" 8 5 static > "$fn" 2>&1;then
     echo "$fn $(tail -1 "$fn")"
 else echo "FAIL $fn $(tail -2 "$fn")";fi
}
if [[ $section == hard || $section == both ]];then
 for c in HTC_336_4438 OPF_10000 power197k ckt11752_dc_1;do
    run retry auto 0
    run scale auto 0 EQUIL=1
    run binary auto 0 EQUIL=2
    run force auto 0 FORCE_IR=1
    f="mtx/$c.mtx"
    if timeout 220 env OMP_NUM_THREADS=48 taskset -c 0-47 "$out/rounded" "$f" 48 "$out/$c.bin" > "$out/$c.quad" 2>&1;then
      sha256sum "$out/$c.bin" >> "$out/pairs.sha256"
      run reference auto 0 PAIRED_RHS="$out/$c.bin" FORCE_IR=1
      run balanced auto 0 PAIRED_RHS="$out/$c.bin" FORCE_IR=1 EQUIL=2
      run classic 6 0 PAIRED_RHS="$out/$c.bin" FORCE_IR=1
    else echo "no high precision reference $c";tail -3 "$out/$c.quad";fi
    if [[ -f "$ref/pairs/$c.bin" ]] && grep -q 'PAIRS count' "$ref/physical/$c--pairs--0--static.log";then
       run physical auto 0 PAIRED_RHS="$ref/pairs/$c.bin"
       run physical-balanced auto 0 PAIRED_RHS="$ref/pairs/$c.bin" EQUIL=1 FORCE_IR=1
    fi
 done
 for c in twotone pre2 onetone1 ASIC_100k ASIC_680k;do
   run retry auto 0
   run binary auto 0 EQUIL=2
 done
fi
if [[ $section == order || $section == both ]];then
 for c in TSOPF_FS_b39_c7 TSOPF_RS_b39_c19 ckt11752_tr_0 ckt11752_dc_1 hvdc1 mult_dcop_01;do
    run retry auto 0
    for p in frozen6 frozen9 red rednd amd metis scc sccnd;do
        run scan "$p" 0
        run block "$p" 1024
    done
    for p in red rednd frozen9;do
        run scale "$p" 0 EQUIL=2
        run numeric "$p" 0 PIVOT_TOL=0.01 QUOTA=500000000
    done
 done
fi
date -u
