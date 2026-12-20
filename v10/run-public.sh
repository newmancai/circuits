#!/usr/bin/env bash
# Use a new unpacked directory for each build configuration.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
unset PYTHONOPTIMIZE
export PYTHONDONTWRITEBYTECODE=1
if [[ -n "${PYTHONHOME:-}" ]]; then echo "Use the system Python 3.12 without PYTHONHOME";exit 2;fi
action=${1:-help}
case "$action" in
 verify) sha256sum -c --quiet SHA256SUMS; echo VERIFIED; exit;;
 build1) exec bash portable/build1.sh;;
 build2) exec bash portable/build2.sh "${2:-all}";;
 build) bash portable/build2.sh all; exec bash portable/build1.sh;;
 help|-h|--help)
  cat <<'USAGE'
bash run-public.sh verify
bash run-public.sh build | build1 | build2 [cpu|service|all]
bash run-public.sh public100 [new-directory] [stock,share,strict,kf,branch19|validate|reuse|ablate|...]
bash run-public.sh simulate [new-directory] [kf|strict|snapshot]
bash run-public.sh public9 [new-directory] [ours|smoke|race|cli|cpu|external|options]
bash run-public.sh operators [new-directory]
bash run-public.sh legacy [new-directory] [cu08|match08|ckgpu|pilot]
bash run-public.sh service [new-directory] [unit|cpu|short|gpu|trace|fleet|mini|fleet2|dynamicwire]
bash run-public.sh scale|stress|challenge|grids [new-directory]
bash run-public.sh ratios [new-directory]
Environment: CPUS=32-47 REPEATS=3 DEVICES=0,1,2,3,4,5,6,7 NG_ENGINE=align1 LU_DIR=thin3
USAGE
  exit;;
 public100|simulate|public9|operators|service|scale|stress|challenge|grids|legacy|ratios) ;;
 *) echo "Unknown action. Use help.";exit 2;;
esac
for key in ${!H2_@};do unset "$key";done
unset NG_BASE H2_CASE PEERS SEQUENCE PAIRED_RHS CUDSS_GRAPH STATIC_PIVOTS COMBINED_PHASE OPS REPLAY
d=${2:-"${action}_$(date +%Y%m%d_%H%M%S)_$$"}
[[ ! -e "$d" && "$d" =~ ^[A-Za-z0-9_][A-Za-z0-9_.-]*$ ]] || { echo "Choose an unused simple directory name in the kit";exit 2; }
v=${NG_ENGINE:-align1}
export REPEATS=${REPEATS:-3}
[[ "$REPEATS" =~ ^([1-9]|1[0-9]|20)$ ]] || { echo "Set REPEATS=1..20"; exit 2; }
export DEVICES=${DEVICES:-${CUDA_VISIBLE_DEVICES:-0}}
mask=$(python3 -B portable/mask.py)
run=(taskset -c "$mask" bash)
echo "action=$action output=$d host=$(hostname) CPU=$mask devices=$DEVICES repeats=$REPEATS"
case "$action" in
 public100) exec "${run[@]}" portable/compare100.sh "$d" "$v" "${3:-stock,share,strict,kf,branch19}" "$REPEATS";;
 simulate) source env.sh;exec taskset -c "$mask" python3 -B portable/simulate.py "$d" "$v" "${3:-kf}";;
 public9) exec "${run[@]}" portable/compare9.sh "$d" "${3:-ours}";;
 operators) exec "${run[@]}" portable/compare9.sh "$d" op;;
 legacy)
  m=${3:-match08}
  case "$m" in cu08|match08|ckgpu|pilot) ;; *) echo 'legacy requires cu08, match08, ckgpu, or pilot';exit 2;;esac
  exec "${run[@]}" publicbench/legacy.sh "$d" "$m";;
 service)
  m=${3:-cpu}
  s=mixed1
  if [[ "$m" == trace ]];then s=trace1;fi
  case "$m" in fleet|mini|fleet2|dynamicwire) s=fleet1;;esac
  exec "${run[@]}" mix/bench.sh "$d" "$s" "$m" "$REPEATS";;
 scale) exec "${run[@]}" portable/scaling.sh "$d" "$v" "$REPEATS";;
 stress) mkdir "$d";exec "${run[@]}" portable/stress.sh "$v" "$d/run_";;
 challenge) mkdir "$d";export SEED_LIST=${SEED_LIST:-blind};exec "${run[@]}" study/stress.sh "$v" "$d/new" "${3:-0,1,g16,g17,g18,g19,g20}";;
 grids) exec "${run[@]}" front/diagnose.sh "$d";;
 ratios) exec "${run[@]}" checkpoint/vary.sh "$d" "${NG_ENGINE:-cohort1}";;
esac
