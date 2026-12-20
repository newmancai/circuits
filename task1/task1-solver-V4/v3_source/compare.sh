#!/usr/bin/env bash
# Serialize on each node. Rotate the three process orders to limit time drift.
set -euo pipefail
out=${1:-paired}
mkdir "$out"
: "${CUDA_VISIBLE_DEVICES:?Set a single idle physical GPU}"
[[ $CUDA_VISIBLE_DEVICES =~ ^[0-7]$ ]] || exit 2
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
(cd "$MTX_DIR";sha256sum -c -) <matrices.sha256 > "$out/hashes"
{ hostname;date -u; nvidia-smi --query-gpu=index,name,memory.used,utilization.gpu,driver_version --format=csv
  echo "CUDA_VISIBLE_DEVICES=$CUDA_VISIBLE_DEVICES"
  sha256sum solve "$MTX_DIR/extra" "$MTX_DIR/bench10" "$CKTSO_DIR/libcktso.so" libcktsogpu.so *.c *.cpp *.cuh input.inc
  /usr/local/cuda/bin/nvcc --version; } >"$out/env"
for p in 1 2 3;do
 case $p in
  1) order='auto cu08 cu10';;
  2) order='cu08 cu10 auto';;
  3) order='cu10 auto cu08';;
 esac
 for c in ${CASES:-rajat13 add32 rajat27 rajat26 bcircuit ASIC_680ks twotone G2_circuit ASIC_100k ASIC_100ks};do
  for mode in $order; do
   active=$(nvidia-smi -i "$CUDA_VISIBLE_DEVICES" --query-compute-apps=pid --format=csv,noheader)
   if [[ -n "$active" ]];then echo "GPU busy before $p $c $mode";exit 3;fi
   dest="$out/$mode-$c-$p.log"
   file="$MTX_DIR/$c.mtx"
   case $mode in
    auto) cmd=(env LD_LIBRARY_PATH="$PWD:$CKTSO_DIR:${LD_LIBRARY_PATH:-}" ./solve "$file" auto 16 0 7 static);;
    cu08) cmd=(env ACC_METHOD=match "$MTX_DIR/extra" "$file" keep default);;
    cu10) cmd=("$MTX_DIR/bench10" "$file" keep default);;
   esac
   if timeout 100 "${cmd[@]}" > "$dest" 2>&1;then
    echo "$p $c $mode $(tail -1 "$dest")"
   else
    echo "FAIL $p $c $mode rc=$? $(tail -2 "$dest")"
   fi
  done
 done
done
