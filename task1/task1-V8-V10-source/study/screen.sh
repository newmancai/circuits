#!/bin/bash
# After the 60-matrix evaluation only. Never splice a best row into the main table.
source env.sh
dst=$1
base=$2
mkdir "$dst"
sha256sum -c "$base/build.sha256" > "$dst/check"
sha256sum -c "$base/input.sha256" >> "$dst/check"
export OMP_DYNAMIC=FALSE OMP_NUM_THREADS=16
unset OMP_PLACES OMP_PROC_BIND OMP_WAIT_POLICY || true
run(){
  local tag=$1 order=$2 t=$3
  shift 3
  local out="$dst/$c--$tag.log"
  if [[ -n "$(nvidia-smi -i "$CUDA_VISIBLE_DEVICES" --query-compute-apps=pid --format=csv,noheader)" ]];then echo busy;exit 6;fi
  if timeout 90 taskset -c 16-31 env "$@" "$base/plus" "$f" 10 "$order" "$t" 8 5 static > "$out" 2>&1;then echo "$out $(tail -1 "$out")"
  else echo "$out FAILED $(tail -1 "$out")"; fi
}
for c in TSOPF_FS_b9_c6 TSOPF_RS_b162_c1 meg4 circuit_3 adder_dcop_01 ckt11752_dc_1 TSOPF_RS_b39_c19 TSOPF_FS_b39_c19 HTC_336_9129 HTC_336_4438 twotone G2_circuit;do
 f="external/mtx/$c.mtx"
 [[ -e "$f" ]] || f="mtx/$c.mtx"
 [[ -e "$f" ]] || f="$MTX_DIR/$c.mtx"
 case "$c" in
  twotone)
    run auto auto 0
    run binary auto 0 EQUIL=2
    run dual auto 0 EQUIL=1
    run full red 1280 ALT=5 QUOTA=1200000000
    run contract auto 0 PLANS=2
    run aggressive red 1280 KIND=3 LIMIT=144
    run compact red 1280 KIND=3 LIMIT=64
    ;;
  G2_circuit)
    for o in rednd metis red amd;do run "$o" "$o" 1280;done
    ;;
  HTC*)
    for o in red rednd metis;do
      run "$o" "$o" 0 EQUIL=2 QUOTA=800000000 PIVOT_TOL=0.01
    done
    ;;
  TSOPF_FS_b39_c19)
    for o in red rednd metis;do run "$o" "$o" 0 EQUIL=2;done
    ;;
  *)
    run auto auto 0
    for o in red rednd amd metis scc sccnd frozen6 frozen9;do
       run "$o" "$o" 0
    done
    if [[ "$c" == TSOPF* || "$c" == ckt* ]];then
      for o in red rednd amd metis frozen6 frozen9;do run "dual-$o" "$o" 0 EQUIL=2;done
      for o in red amd;do run "full-$o" "$o" 0 EQUIL=2 QUOTA=600000000 PIVOT_TOL=0.01;done
    fi
    ;;
 esac
done
echo FINISHED
