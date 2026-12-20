#!/bin/bash
source env.sh
dest="${1:?output dir}"
mkdir "$dest"
unset FAST FRONT_THREADS OLD_NORM OLD_BACK OLD_PANEL NO_GRAPH INDIRECT PAGEABLE CPU_MAP ACC_METHOD
[[ "$CUDA_VISIBLE_DEVICES" =~ ^[0-7]$ ]]
(cd "$MTX_DIR";sha256sum -c -) < matrices.sha256 > "$dest/matrices"
{ hostname; date -u; echo "physical_GPU=$CUDA_VISIBLE_DEVICES";nvidia-smi --query-gpu=index,name,memory.used,utilization.gpu,driver_version --format=csv
 nvcc --version;sha256sum solver ref08 ref10 "$CKTSO_DIR/libcktso.so" *.cu *.h *.cuh *.inc *.cpp official.sh;ldd solver;ldd ref08;ldd ref10; } > "$dest/env"
run(){
    local mode=$1 seq=$2 count=$3
    file="$MTX_DIR/$c.mtx"
    case $mode in
      cu08) cmd=(env ACC_METHOD=match ./ref08 "$file" keep default);;
      cu10) cmd=(./ref10 "$file" keep default);;
      v5) cmd=(./solver "$file" 5 0 0 48 "$count" "$seq");;
      v6) cmd=(./solver "$file" 6 0 2048 48 "$count" "$seq");;
      v7) cmd=(./solver "$file" 7 auto 0 8 "$count" "$seq");;
      reuse) cmd=(./solver "$file" 7 reuse 0 8 "$count" "$seq");;
    esac
    test -z "$(nvidia-smi -i "$CUDA_VISIBLE_DEVICES" --query-compute-apps=pid --format=csv,noheader)" || { echo "busy before $mode $c";exit 3; }
    log="$dest/$seq-$mode-$c-$proc.log"
    if timeout 100 "${cmd[@]}" > "$log" 2>&1;then
        echo "$proc $mode $c $seq $(tail -1 "$log")"
    else
        echo "FAIL $log $(tail -3 "$log")"
    fi
}
for proc in 1 2 3;do
    case $proc in
      1) methods='v7 cu08 v5 cu10 v6 reuse';;
      2) methods='cu10 v6 reuse v7 cu08 v5';;
      3) methods='reuse v5 cu08 v6 cu10 v7';;
    esac
    for c in ASIC_100k ASIC_100ks ASIC_680ks G2_circuit twotone;do
        for mode in $methods;do run "$mode" static 7;done
    done
done
proc=1
for c in ASIC_100k ASIC_100ks ASIC_680ks G2_circuit twotone;do
 for seq in scaled perturb;do run v7 "$seq" 5; done
done
date -u
