#!/bin/bash
source env.sh
out=$1
mkdir "$out"
test -z "$(nvidia-smi -i "$CUDA_VISIBLE_DEVICES" --query-compute-apps=pid --format=csv,noheader)"
{ hostname; date -u; nvidia-smi --query-gpu=index,name,memory.used,utilization.gpu,driver_version --format=csv; echo "GPU=$CUDA_VISIBLE_DEVICES"; sha256sum solver *.cu *.cuh *.h *.inc "$CKTSO_DIR/libcktso.so";nvcc --version; } > "$out/env"
for proc in $(seq 1 "${PROCS:-1}");do
 for c in ${CASES:-ASIC_100k ASIC_100ks ASIC_680ks G2_circuit twotone};do
  for v in ${VERSIONS:-5 6};do
   for ord in ${ORDERS:-0};do
    log="$out/$c-$v-$ord-$proc.log"
    if timeout 120 ./solver "$MTX_DIR/$c.mtx" "$v" "$ord" "${TAIL:-2048}" "${THRESHOLD:-48}" "${REPS:-3}" "${SEQ:-static}" > "$log" 2>&1;then
        echo "$c $proc $(tail -1 "$log")"
    else
        echo "FAIL $log $(tail -3 "$log")"
    fi
   done
  done
 done
done
