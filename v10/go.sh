#!/usr/bin/env bash
# Run from an unpacked, unsymlinked tree on the target system.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
if [[ ! -d nextsp && -f ./dispatch.inc ]]; then cd ..; fi
unset PYTHONOPTIMIZE PYTHONHOME
export PYTHONDONTWRITEBYTECODE=1
action=${1:-help}
if [[ $# -gt 0 ]];then shift;fi
if [[ "$action" == help || "$action" == --help ]];then
 cat <<'HELP'
bash go.sh verify
bash go.sh build [cpu]
bash go.sh stock out
bash go.sh run out [cpu|v2|dc|flow|auto|engage|throughput|notify|pressure] [input-dir]
bash go.sh bench out [repetitions] [warm|cold] [one|four|many|surges|paced|sync] [public|controls-dir] [methods]
bash go.sh grade bench-output
bash go.sh controls out [D|E|F|G|H] [both|gear5|trap5]
bash go.sh replay out controls-dir [methods]
bash go.sh paired out [repetitions]
bash go.sh check paired-output
bash go.sh math out [repetitions]
bash go.sh scan out [novel/100/0|fresh/100/140|test/40/0|cap/8,20,30,34,45,66,80,90/19750504] [repetitions]
bash go.sh multi out [repetitions] [sync|async] [public|mix] [tables]
bash go.sh stream out [repeat-12|queue.json] [auto|flow|cpu|v2|dc|fixed|backlog|napauto|engage|throughput|notify|pressure] [width]
bash go.sh traffic out [repetitions] [bursts|gentle|repeat-12] [warm|cold]
bash go.sh campaign out scan-output [repetitions] [waves|sync|surges] [cpu,flow1,flow2,flow4,flow8,dc2,fixed2]
bash go.sh serial out [repetitions]
bash go.sh summarize
Use new output names, CPUS=32-47, CUDA_VISIBLE_DEVICES=0 or 0,1.
For terminal-only recovery set NX_RECOVERY=7. For a physical-time progress
guard set NX_RECOVERY=9. Add two-window density detection with NX_RECOVERY=10.
Use trusted inputs only.
For run/stream only, NX_MATH=strict (default) keeps native DC and TRTOL.
NX_MATH=vector2 or checked2 opts into cross-instance prediction with TRTOL 2.
NX_MATH=meshchecked2 adds convergence and step proposals. Compare against
strict and an independent reference whenever changing the numerical method.
HELP
 exit 0
fi
if [[ "$action" == verify ]];then sha256sum --quiet -c SHA256SUMS;echo 'Archive verified';exit;fi
if [[ "$action" == summarize ]];then
 [[ -f nextsp/g0010-prR.tgz ]] || { echo 'Use the full evidence archive for summarize';exit 2; }
 export NX_COPY_RESULTS=1
 python3 -B nextsp/summarize.py
 python3 -B nextsp/grids.py
 python3 -B nextsp/verify_inputs.py
 python3 -B nextsp/longcheck.py
 python3 -B nextsp/finecheck.py
 python3 -B nextsp/mathtest.py
 python3 -B nextsp/campaign_results.py
 python3 -B nextsp/holdout_results.py
 python3 -B nextsp/joint_accuracy.py
 python3 -B nextsp/joint_results.py
 exec python3 -B nextsp/dashboard.py
fi
export CPUS=${CPUS:-32-47}
export CUDA_VISIBLE_DEVICES=${CUDA_VISIBLE_DEVICES-0}
if [[ "$action" != stream && "$action" != run ]];then unset NX_MATH;fi
[[ ${NX_BOOT_FLOOR:-8} =~ ^[1-9][0-9]{0,3}$ ]] || { echo 'Bad NX_BOOT_FLOOR';exit 2; }
[[ $CPUS =~ ^[0-9]+-[0-9]+$ ]] || { echo 'Use 16 contiguous CPUs';exit 2; }
if [[ "$action" == campaign ]];then
 export NX_RECOVERY=10 NX_BOOT_FLOOR=8
elif [[ "$action" == scan || "$action" == traffic ]];then
 export NX_RECOVERY=${NX_RECOVERY:-10}
else
 export NX_RECOVERY=${NX_RECOVERY:-0}
fi
for k in ${!H2_@} ${!NS_@}; do unset "$k";done
unset NX_SLOTS NX_ARM NG_BASE SEQUENCE RHS_INDEX PAIRED_RHS
export CKTSO_DIR=$PWD
source env.sh
if [[ "$action" == build ]];then
 sha256sum --quiet -c nextsp/archive.sha256
 if [[ ! -e single_cpu/compiled.sha256 ]];then taskset -c "$CPUS" bash run-accelerated.sh native-build;fi
 sha256sum --quiet -c single_cpu/compiled.sha256
 if [[ ! -e nvMain/build.sha256 ]];then taskset -c "$CPUS" bash nextsp/build.sh nvMain;fi
 sha256sum --quiet -c nvMain/build.sha256
 if [[ ${1:-all} != cpu ]];then
  if [[ ! -e cudaMain/compiled.sha256 ]];then
   NX_TUNE=1985 taskset -c "$CPUS" bash nextsp/gpu.sh cudaMain resident
   sha256sum cudaMain/{resident,nxmode.h,dag.cuh,model.cuh} nextsp/{core.cuh,resident.cu,channel.h,wire2.h,dag.py,gpu.py} >cudaMain/compiled.sha256
  fi
  sha256sum --quiet -c cudaMain/compiled.sha256
 fi
 echo 'BUILD_OK'
 exit 0
fi
[[ $# -ge 1 && "$1" =~ ^[a-zA-Z0-9][a-zA-Z0-9_-]{0,39}$ ]] || { echo 'Give a short output directory name';exit 2; }
out=$1;shift
if [[ "$action" == grade ]];then
 exec taskset -c "$CPUS" python3 -B nextsp/grade_joint.py "$out"
fi
if [[ "$action" == check ]];then
 taskset -c "$CPUS" python3 -B nextsp/check_waves.py . "$out/b000" "$out/b000" "$out/official_stock"
 taskset -c "$CPUS" python3 -B nextsp/check_waves.py . "$out/b003" "$out/b000" "$out/official_dc"
 exec taskset -c "$CPUS" python3 -B nextsp/check_waves.py . "$out/b006" "$out/b000" "$out/official_flow"
fi
[[ ! -e "$out" ]] || { echo 'Use a fresh output directory';exit 2; }
sha256sum --quiet -c nvMain/build.sha256
cpu='p0_split-100_fan-1'
dc='p0_gpu-3_workers-100_poll-120_begin-8_rounds-94_nice-15_gate-0_direct-1_pass-2_split-100_fan-1_width-32'
fixed='p0_gpu-1_workers-100_poll-120_begin-8_rounds-94_nice-15_gate-0_direct-1_pass-2_split-100_fan-1'
rich="${dc}_tr-4_span-16_tpoll-30_trnice-0_pool-100_stick-100_patch-3"
flow="${rich}_fleet-120"
retry='_regrid-9_div-16'
math='p0_noclone-1,p4_noclone-1,p4_noclone-1_phy-1,p4_noclone-1_phy-2,p4_noclone-1_phy-3,p4_noclone-1_phy-4,p4_noclone-1_cross-1,p4_noclone-1_cross-2,p4_noclone-1_cross-3,p4_noclone-1_cross-4,p4_noclone-1_cross-4_centers-8,p4_noclone-1_cross-4_radius-1,p1_noclone-1'
py=(taskset -c "$CPUS" python3 -B -u)
IFS=, read -ra visible <<< "$CUDA_VISIBLE_DEVICES"
cards=${#visible[@]}
case "$action" in
 stock) exec taskset -c "$CPUS" bash run-accelerated.sh quick "$out" stock;;
 controls) exec "${py[@]}" nextsp/holdout.py "$out" "${1:-G}" "${2:-both}";;
 math) exec "${py[@]}" nextsp/measure.py nvMain "$out" "$math" "${1:-3}";;
 run)
  method=${1:-auto}
  case "$method" in
    cpu|v2) ;;
    auto|engage|throughput) if [[ ${NX_BOOT_FLOOR:-8} == 1 && $cards -gt 0 && -x cudaMain/resident ]];then sha256sum --quiet -c cudaMain/compiled.sha256;"${py[@]}" nextsp/idle.py;fi;;
    dc|flow|notify|pressure) sha256sum --quiet -c cudaMain/compiled.sha256;"${py[@]}" nextsp/idle.py;;
    *) echo 'Invalid method. Run bash go.sh help'; exit 2;;
  esac
  exec "${py[@]}" nextsp/stream.py nvMain cudaMain "$out" "$cards" 1 "$method" "single-${2:-publicsrc/task2}";;
 stream)
  if [[ ${2:-auto} != cpu && ${2:-auto} != v2 && $cards -gt 0 && -x cudaMain/resident ]];then
   sha256sum --quiet -c cudaMain/compiled.sha256
   "${py[@]}" nextsp/idle.py
  fi
  exec "${py[@]}" nextsp/stream.py nvMain cudaMain "$out" "$cards" "${3:-4}" "${2:-auto}" "${1:-repeat-12}";;
esac
sha256sum --quiet -c cudaMain/compiled.sha256
"${py[@]}" nextsp/idle.py
case "$action" in
 paired) exec "${py[@]}" nextsp/paired.py nvMain cudaMain "$out" "stock,v2,$cpu,$dc,$fixed,$dc$retry,$flow,$rich" "${1:-6}";;
 bench)
  export NX_RELAYS=${NX_RELAYS:-1}
  alg=strict-cpu,strict-dcwake0,t2-cpu,x2-cpu,g2-cpu,g2-ready1,m2-cpu,m2-ready1,mc2-cpu,mc2-ready1,uc1-cpu,uc1-ready1,uc2-ready1
  if [[ ${2:-warm} == cold ]];then alg=strict-auto,t2-auto,g2-engage,m2-engage,mc2-engage,m2-ready1;fi
  exec "${py[@]}" nextsp/joint.py nvMain cudaMain "$out" "$cards" "${2:-warm}" "${3:-one}" "${4:-public}" "${5:-$alg}" "${1:-6}";;
 replay)
  "${py[@]}" nextsp/accuracy_sweep.py run nvMain cudaMain/resident "$out" "${1:?give the controls directory}" "${2:-x2,xg2t2,xm5t2,seedc1t2,seedg2t2,seedm5t2,gpuxm5t2,gpuseedm5t2}"
  exec "${py[@]}" nextsp/accuracy_sweep.py check "$out";;
 scan)
  case "$NX_RECOVERY" in
    7|8|9|10|11) retry="_regrid-${NX_RECOVERY}_div-16";;
    1) retry="_regrid-6_div-16";;
    0) retry="";;
    *) exit 2;;
  esac
  exec "${py[@]}" nextsp/scan.py nvMain cudaMain "$out" "$cpu$retry,$flow$retry,$fixed$retry" "${1:-frontier/60/0}" "${2:-0}";;
 multi) export NX_SHARED_CORES=1
  exec "${py[@]}" nextsp/multibatch.py nvMain cudaMain "$out" "$cards" "${1:-4}" "${2:-sync}" v2,pinned,guided,fixedpatch,patch3,flow "${4:-4}" "${3:-public}";;
 traffic)
  mode=${3:-warm}
  choices=cpu,dc,fixed,all,flow,balance
  if [[ $mode == cold ]];then choices=cpu,auto,flow;fi
  exec "${py[@]}" nextsp/streambench.py nvMain cudaMain "$out" "$cards" 4 "${1:-3}" "${2:-bursts}" "$choices" "$mode";;
 serial) export NX_RECOVERY=0
  exec "${py[@]}" nextsp/series_bench.py nvMain cudaMain "$out" 1 "${1:-4}" 1,4,8,16 v2,auto;;
 campaign)
  exec "${py[@]}" nextsp/campaign.py nvMain cudaMain "$out" "${1:?supply a completed novel scan}" "${2:-3}" "${3:-waves}" "${4:-cpu,flow1,flow2,flow4,flow8,dc2,fixed2}";;
 *) echo "Unknown action $action";exit 2;;
esac
