#!/usr/bin/env bash
# Single GPU, standalone by default. Build and example files are project-local.
set -euo pipefail
base=$(cd -- "$(dirname -- "$0")" && pwd -P)
export CUDA_HOME=${CUDA_HOME:-/usr/local/cuda}
export PATH="$CUDA_HOME/bin:$PATH"
export LD_LIBRARY_PATH="$base:$CUDA_HOME/lib64:${LD_LIBRARY_PATH:-}"
export OMP_NUM_THREADS=${FRONT_THREADS:-16}
export OMP_DYNAMIC=FALSE
export OPENBLAS_NUM_THREADS=1
mode=${X_BACKEND:-open}
if [[ "$mode" == open ]];then
 ex=bench;app=solve;flags=(-DNO_CKTSO);libs=()
elif [[ "$mode" == cktso ]];then
 : "${CKTSO_DIR:?set CKTSO_DIR to the licensed CPU library directory}"
 [[ "$CKTSO_DIR" = /* ]] || { echo 'use an absolute CKTSO_DIR' >&2;exit 2; }
 export LD_LIBRARY_PATH="$CKTSO_DIR:$LD_LIBRARY_PATH"
 ex=mixed;app=mixed_solve;flags=(-I"$CKTSO_DIR");libs=(-L"$CKTSO_DIR" -lcktso)
else echo 'X_BACKEND must be open or cktso' >&2;exit 2;fi
case "${1:-help}" in
  extract)
    shift
    python3 "$base/x_inputs.py" "$@";;
  check)
    cd "$base";sha256sum -c MANIFEST.sha256;;
  build)
    cd "$base"
    sha256sum -c xsrc.sha256 > /dev/null
    export DEPS="$base/archives" NGSPICE_DIR="$base/ngspice-47"
    export CKTSO_DIR="${CKTSO_DIR:-$base}"
    bash dependencies.sh
    mkdir -p xbin
    for item in "v:$ex" "solve:$app";do
      name=${item#*:};file=${item%:*}
      nvcc -std=c++17 -O3 -arch=sm_90 -lineinfo -Xcompiler=-fopenmp,-ffp-contract=off -Ixsrc "${flags[@]}" "xsrc/$file.cu" -L. -lamd810 -lnd810 -lgomp "${libs[@]}" -o "xbin/$name"
      ldd "xbin/$name" > "xbin/$name.ldd"
      if grep -Eiq 'libglu|libcudss|not found' "xbin/$name.ldd";then cat "xbin/$name.ldd";exit 4;fi
      if [[ "$mode" == open ]] && grep -Eiq 'cktso' "xbin/$name.ldd";then exit 4;fi
      cuobjdump -sass "xbin/$name" |sha256sum > "xbin/$name.sass"
      echo "Built xbin/$name ($mode)"
    done;;
  bench)
    [[ $# -ge 2 && $# -le 3 ]] || { echo 'bash x.sh bench A.mtx [static|perturb|scaled]' >&2; exit 2; }
    [[ -x "$base/xbin/$ex" ]] || { echo 'Run bash x.sh build first' >&2;exit 2; }
    export SYMBOLIC_BUDGET=${SYMBOLIC_BUDGET:-$(awk '!/^%/ && NF==3 {print ($1>=1000000?275000000:155000000);exit}' "$2")}
    exec "$base/xbin/$ex" "$2" 10 auto 0 8 7 "${3:-static}";;
  solve)
    [[ $# == 4 ]] || { echo 'bash x.sh solve A.mtx B.mtx X.mtx' >&2;exit 2; }
    [[ -x "$base/xbin/$app" ]] || { echo 'Run bash x.sh build first' >&2;exit 2; }
    exec "$base/xbin/$app" "$2" "$3" "$4";;
  demo)
    cd "$base"
    bash x.sh check > /dev/null
    bash x.sh extract
    bash x.sh build
    bash x.sh bench examples/twotone.mtx;;
  *)
    echo 'bash x.sh demo'
    echo 'bash x.sh check'
    echo 'bash x.sh extract [--all]'
    echo 'bash x.sh build'
    echo 'bash x.sh bench examples/twotone.mtx [static|perturb|scaled]'
    echo 'bash x.sh solve examples/add32.mtx examples/add32_b.mtx answer.mtx';;
esac
