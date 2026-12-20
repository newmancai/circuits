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
    python3 "$base/x2_inputs.py" "$@";;
  check)
    cd "$base";sha256sum -c MANIFEST.sha256;;
  build)
    cd "$base"
    sha256sum -c x2src.sha256 > /dev/null
    export DEPS="$base/archives" NGSPICE_DIR="$base/ngspice-47"
    export CKTSO_DIR="${CKTSO_DIR:-$base}"
    bash dependencies.sh
    mkdir -p x2bin
    g++ -O3 -std=c++17 -ffp-contract=off verify_solution.cpp -o x2bin/verify
    for item in "v:$ex" "solve:$app";do
      name=${item#*:};file=${item%:*}
      nvcc -std=c++17 -O3 -arch=sm_90 -lineinfo -Xcompiler=-fopenmp,-ffp-contract=off -Ix2src "${flags[@]}" "x2src/$file.cu" -L. -lamd810 -lnd810 -lgomp "${libs[@]}" -o "x2bin/$name"
      ldd "x2bin/$name" > "x2bin/$name.ldd"
      if grep -Eiq 'libglu|libcudss|libcublas|not found' "x2bin/$name.ldd";then cat "x2bin/$name.ldd";exit 4;fi
      if [[ "$mode" == open ]] && grep -Eiq 'cktso' "x2bin/$name.ldd";then exit 4;fi
      cuobjdump -sass "x2bin/$name" |sha256sum > "x2bin/$name.sass"
      echo "Built x2bin/$name ($mode)"
    done;;
  bench)
    [[ $# -ge 2 && $# -le 3 ]] || { echo 'bash x2.sh bench A.mtx [static|perturb|scaled]' >&2; exit 2; }
    [[ -x "$base/x2bin/$ex" ]] || { echo 'Run bash x2.sh build first' >&2;exit 2; }
    export SYMBOLIC_BUDGET=${SYMBOLIC_BUDGET:-$(awk '!/^%/ && NF==3 {print ($1>=1000000?275000000:155000000);exit}' "$2")}
    exec "$base/x2bin/$ex" "$2" 10 auto 0 8 7 "${3:-static}";;
  solve)
    [[ $# == 4 ]] || { echo 'bash x2.sh solve A.mtx B.mtx X.mtx' >&2;exit 2; }
    [[ -x "$base/x2bin/$app" ]] || { echo 'Run bash x2.sh build first' >&2;exit 2; }
    exec "$base/x2bin/$app" "$2" "$3" "$4";;
  verify)
    [[ $# == 4 || $# == 5 ]] || { echo 'bash x2.sh verify A.mtx B.mtx X.mtx [reference.pair]' >&2;exit 2; }
    [[ -x "$base/x2bin/verify" ]] || { echo 'Run bash x2.sh build first' >&2;exit 2; }
    shift
    exec "$base/x2bin/verify" "$@";;
  demo)
    cd "$base"
    bash x2.sh check > /dev/null
    bash x2.sh extract
    bash x2.sh build
    bash x2.sh bench examples/twotone.mtx;;
  *)
    echo 'bash x2.sh demo'
    echo 'bash x2.sh check'
    echo 'bash x2.sh extract [--all]'
    echo 'bash x2.sh build'
    echo 'bash x2.sh bench examples/twotone.mtx [static|perturb|scaled]'
    echo 'bash x2.sh solve examples/add32.mtx examples/add32_b.mtx answer.mtx'
    echo 'bash x2.sh verify examples/add32.mtx examples/add32_b.mtx answer.mtx';;
esac
