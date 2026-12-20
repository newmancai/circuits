#!/bin/bash
source env.sh
p=$1
out=$2
mkdir "$out"
sha256sum -c "$p/build.sha256" > "$out/build"
export OMP_NUM_THREADS=1 LD_LIBRARY_PATH="$PWD/$p:$LD_LIBRARY_PATH"
echo "KLU on one CPU core, with one fixed long-double residual and a correction, seven timed solves"
date -u
timeout 600 taskset -c 34 "$p/ki" "$MTX_DIR/twotone.mtx" 7 > "$out/klu.log" 2>&1
tail -2 "$out/klu.log"
date -u
