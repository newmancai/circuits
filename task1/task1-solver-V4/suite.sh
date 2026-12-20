#!/usr/bin/env bash
set -eu
# Run in a fresh output directory. Each combination is a separate OS process.
mkdir -p "$1"
export LD_LIBRARY_PATH="$PWD:$CKTSO_DIR:${LD_LIBRARY_PATH:-}"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
exe=${EXE:-./solve}
cases="${CASES:-ASIC_680ks twotone G2_circuit rajat13 ASIC_100k ASIC_100ks bcircuit rajat26 rajat27 add32}"
nvidia-smi --query-gpu=index,name,memory.used,utilization.gpu,driver_version --format=csv > "$1/env"
hostname >> "$1/env"
for p in $(seq 1 "${PROCS:-1}");do
 for c in $cases;do
  for mode in ${MODES:-gpu}; do
    dest="$1/$mode-$c-$p.log"
    if timeout 90 "$exe" "$MTX_DIR/$c.mtx" "$mode" "${THREADS:-16}" "${ORDER:-0}" "${TRIALS:-7}" "${SEQ:-static}" >"$dest" 2>&1;then
     echo "$c $p $(tail -1 "$dest")"
    else
     echo "FAIL $mode $c rc=$? $(tail -2 "$dest")"
    fi
  done
 done
done
