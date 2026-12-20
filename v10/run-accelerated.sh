#!/usr/bin/env bash
# V2. Use a fresh unpacked copy, Bash and the system Python.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
unset PYTHONOPTIMIZE
export PYTHONDONTWRITEBYTECODE=1
for key in ${!H2_@}; do unset "$key"; done
unset NG_BASE SEQUENCE PAIRED_RHS RHS_INDEX
[[ -z ${PYTHONHOME:-} ]] || { echo 'unset PYTHONHOME before running'; exit 2; }
what=${1:-help}
function compile_one() {
  local stamp=$1
  shift
  if [[ -f "$stamp" ]]; then
    sha256sum --quiet -c "$stamp"
  else
    local start=$(date +%s%N)
    bash "$@"
    sha256sum --quiet -c "$stamp"
    echo "COMPILED $stamp ms=$(( ($(date +%s%N) - start) / 1000000 ))"
  fi
}
case "$what" in
  verify)
    bash run-public.sh verify
    python3 -B evidence/verify.py
    exec python3 -B lab/verify.py ;;
  build|research|capture|dynamic|delay|simd|native-build)
    start_all=$(date +%s%N)
    WITH_SNAPSHOT=1 WITH_ALIGNED=1 bash run-public.sh build2 cpu
    if [[ $what == capture || $what == research ]]; then
      compile_one field0/client.sha256 fieldlab/build.sh field0 observe
      compile_one capture/client.sha256 planlab/build.sh capture trace field0_obj
    fi
    if [[ $what != capture ]]; then
      compile_one field3/client.sha256 fieldlab/build.sh field3 tight
      compile_one vdirect_obj/vector.sha256 vecmath/build.sh vdirect both field3_obj
      compile_one planH/client.sha256 stages/build.sh planH vdirect_obj
      compile_one planO/client.sha256 stencil/build.sh planO pairs vdirect_obj
      test -s planO/niiter.c
    fi
    if [[ $what == native-build ]];then
      compile_one single_cpu/compiled.sha256 native/build.sh
    fi
    if [[ $what == simd ]];then
      compile_one vnative_obj/vector.sha256 packet/build.sh
      bash wide8/compile.sh
    fi
    if [[ $what == dynamic || $what == research || $what == delay ]];then
      compile_one arrival1/client.sha256 arrival/build.sh
      compile_one ready1/client.sha256 traffic/build.sh
    fi
    if [[ $what == delay || $what == research ]];then
      compile_one ready2/client.sha256 traffic/build_delay.sh
    fi
    if [[ $what == research ]]; then
      compile_one field1/client.sha256 fieldlab/build.sh field1 fold
      compile_one field2/client.sha256 fieldlab/build.sh field2 only
      compile_one planA/client.sha256 planlab/build.sh planA plain align1_obj
      compile_one planB/client.sha256 planlab/build.sh planB wide align1_obj
      compile_one planD/client.sha256 planlab/build.sh planD plain+tri align1_obj
      compile_one planI/client.sha256 planlab/build.sh planI plain field3_obj
      compile_one planK/client.sha256 planlab/build.sh planK plain+tri field3_obj
      compile_one vexp_obj/vector.sha256 vecmath/build.sh vexp exp field3_obj
      compile_one planE/client.sha256 planlab/build.sh planE plain+tri vexp_obj
      compile_one planF/client.sha256 planlab/build.sh planF plain+tri vdirect_obj
      compile_one planG/client.sha256 lanes/build.sh planG lanes vdirect_obj
      compile_one vnative_obj/vector.sha256 packet/build.sh
      compile_one planJ/client.sha256 stages/build.sh planJ vnative_obj
      compile_one planM/client.sha256 stencil/build.sh planM observe vdirect_obj
      compile_one planN/client.sha256 stencil/build.sh planN state vdirect_obj
      compile_one polar_obj/vector.sha256 polar/build.sh
      compile_one planP/client.sha256 stencil/build.sh planP pairs polar_obj
    fi
    echo "READY $what ms=$(( ($(date +%s%N) - start_all) / 1000000 ))"
    exit;;
  simulate|quick|native|nativebench|nativecheck|calibrate|bench|stress|cpu9|arrival|models|traffic|latency|quality|blr|outer|process|recovery) ;;
  -h|--help|help)
    cat <<'USAGE'
bash run-accelerated.sh verify
bash run-accelerated.sh native-build
bash run-accelerated.sh native new_result [publicsrc/task2] [check]
REPEATS=5 bash run-accelerated.sh nativebench verify_native
bash run-accelerated.sh nativecheck verify_examples
bash run-accelerated.sh build
bash run-accelerated.sh quick new_result [tail15pDC|tail15pDCcheck|stock|share|kf]
bash run-accelerated.sh simulate results [tail15pDC|tail15pDCcheck|tail15p|tailDC|tail|flowDC|HDC|H|kf|snapshot|stock|share]
REPEATS=5 bash run-accelerated.sh outer cli1
REPEATS=5 bash run-accelerated.sh process cli2
bash run-accelerated.sh recovery diagnostic1
REPEATS=3 bash run-accelerated.sh bench test [stock,share,kf,snapshot,HDC,flowDC,tail,tailDC,tail15p,tail15pDC]
bash run-accelerated.sh stress stress1 [sanity|stress|reuse] [tailDC,tail15pDC,tail15pDCcheck]
bash run-accelerated.sh dynamic
bash run-accelerated.sh traffic stream1 [stagger|burst|groups|train|waves|all]
bash run-accelerated.sh delay
bash run-accelerated.sh latency stream2 [stagger|burst|groups|train|waves|all]
bash run-accelerated.sh capture
bash run-accelerated.sh calibrate firstcase
bash run-accelerated.sh research
bash run-accelerated.sh simd
REPEATS=5 bash run-accelerated.sh bench widthStudy stock,tail15pDC,Qtail15pDC,Rtail15pDC,Ttail15pDC,Rtail15pcheck
bash run-accelerated.sh models models1
bash run-accelerated.sh quality safety [opDirect,opPeer,opWarmStrict,opWarm,Ptail15pDCcheck] [stress]
bash run-accelerated.sh arrival traffic1 [stagger|burst|waves] [cpu|full]
CPU_METHODS=mumps,mkl,ck bash run-accelerated.sh cpu9 controls [smoke|full] [7]
bash run-accelerated.sh blr pair [5] [ASIC_100k,G2,twotone,ASIC_680ks]
Set CPUS to 16 consecutive physical cores. See DEVICE_LAB.md for prerequisites.
USAGE
    exit;;
  *) echo "Unknown mode. Try help.";exit 2;;
esac
d=${2:-"${what}_$(date +%Y%m%d_%H%M%S)_$$"}
[[ ! -e "$d" && "$d" =~ ^[A-Za-z0-9_][A-Za-z0-9_.-]*$ ]] || { echo 'Use a new simple directory name inside the kit'; exit 2; }
if [[ $what == native ]];then
  source env.sh
  if [[ -n ${4:-} ]];then exec single_cpu/simulate "$d" "${3:-publicsrc/task2}" "$4";fi
  exec single_cpu/simulate "$d" "${3:-publicsrc/task2}"
fi
if [[ $what == quick ]];then
  source env.sh
  exec python3 -B -S lab/single.py "$d" "${3:-tail15pDC}"
fi
mask=$(python3 -B portable/mask.py)
reps=${REPEATS:-3}
[[ "$reps" =~ ^([1-9]|1[0-9]|20)$ ]] || { echo 'Set REPEATS=1..20';exit 2; }
execmask=(taskset -c "$mask")
echo "action=$what host=$(hostname) output=$d cpus=$mask"
case "$what" in
  outer) exec "${execmask[@]}" python3 -B lab/outer.py "$d" "$reps";;
  process) exec "${execmask[@]}" python3 -B lab/outer.py "$d" "$reps" mixed;;
  nativebench) sha256sum --quiet -c single_cpu/compiled.sha256
    exec "${execmask[@]}" python3 -B native/compare.py "$d" "$reps";;
  nativecheck) source env.sh
    sha256sum --quiet -c single_cpu/compiled.sha256
    exec "${execmask[@]}" python3 -B native/challenge.py "$d";;
  recovery) source env.sh
    sha256sum --quiet -c planO/client.sha256
    exec "${execmask[@]}" python3 -B lab/recover.py "$d";;
  simulate) source env.sh
    for code in planH planO cohort1;do sha256sum --quiet -c "$code/client.sha256";done
    exec "${execmask[@]}" python3 -B planlab/simulate.py "$d" "${3:-tail15pDC}";;
  calibrate) source env.sh
    sha256sum --quiet -c capture/client.sha256
    exec "${execmask[@]}" python3 -B planlab/calibrate.py "$d";;
  bench) exec "${execmask[@]}" bash planlab/compare.sh "$d" "${3:-stock,share,kf,snapshot,HDC,flowDC,tail,tailDC,tail15p,tail15pDC}" "$reps";;
  stress) exec "${execmask[@]}" bash planlab/stress.sh "$d" "${3:-sanity}" "${4:-tailDC,tail15pDC,tail15pDCcheck}";;
  quality) exec "${execmask[@]}" bash planlab/quality.sh "$d" "${3:-opDirect,opPeer,opWarmStrict,opWarm,Ptail15pDCcheck}" "${4:-stress}";;
  traffic) exec "${execmask[@]}" bash traffic/run.sh "$d" "${3:-stagger}" "$reps";;
  latency) exec "${execmask[@]}" bash traffic/latency.sh "$d" "${3:-train}" "$reps";;
  blr) exec "${execmask[@]}" bash cpusuite/same.sh "$d" "${3:-5}" "${4:-ASIC_100k,G2,twotone,ASIC_680ks}";;
  models) exec "${execmask[@]}" bash fieldlab/compare.sh "$d" "${3:-stock,kf,fold,cache,flags,inline,snapshot,snapFold,snapCache,snapInline}" "$reps";;
  arrival) export DEVICES=${DEVICES:-${CUDA_VISIBLE_DEVICES:-0}}
    exec "${execmask[@]}" bash arrival/run.sh "$d" "${3:-stagger}" "${4:-cpu}" "$reps";;
  cpu9) exec "${execmask[@]}" bash cpusuite/run.sh "$d" "${3:-smoke}" "${4:-7}";;
esac
