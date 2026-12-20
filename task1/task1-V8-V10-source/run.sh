#!/usr/bin/env bash
set -euo pipefail
# All file arguments are relative to the project root.
cd -- "$(dirname -- "$0")"
export DEPS=${DEPS:-$PWD/archives}
source env.sh
case ${1:-help} in
  extract)
    sha256sum -c offline.sha256
    python3 fetch.py --extract
    python3 rhs.py
    python3 external/get.py --extract
    ;;
  build)
    bash small/standalone.sh
    if [[ ${2:-all} == cpu ]];then bash app/build.sh cpu
    else
      bash build_open.sh
      bash app/build.sh
      nvcc -std=c++17 -O3 -I. -DNO_CKTSO -arch=sm_90 -Xcompiler=-fopenmp,-ffp-contract=off -lineinfo stream/wide.cu -L. -lamd810 -lnd810 -lgomp -o v10_open_wide
    fi
    ;;
  solve|bench)
    python3 app/route.py "$@"
    ;;
  *)
    echo 'bash run.sh extract'
    echo 'bash run.sh build [cpu]'
    echo 'bash run.sh bench mtx/twotone.mtx [--backend auto|gpu|cpu] [--sequence static|perturb|scaled]'
    echo 'bash run.sh solve mtx/add32.mtx rhs/add32.mtx result.mtx [--backend auto|gpu|cpu]'
    ;;
esac
