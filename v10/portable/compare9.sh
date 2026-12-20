#!/usr/bin/env bash
source env.sh
d=$1
mode=$2
export CUDA_VISIBLE_DEVICES=${DEVICES:-${CUDA_VISIBLE_DEVICES:-0}}
export LD_LIBRARY_PATH="$PWD/pubklu:$LD_LIBRARY_PATH"
mkdir "$d"
export LU_DIR=${LU_DIR:-thin3}
(cd publicsrc/task1; sha256sum -c SHA256SUMS >/dev/null)
files=(pubklu/ready.sha256 branch5/{app,input}.sha256)
if [[ "$LU_DIR" == thin3 ]];then files+=(thin3/{app,input,thin}.sha256);fi
if [[ "$mode" == op ]];then files+=(kernels5/{app,input}.sha256);fi
if [[ "$mode" == race || "$mode" == external || "$mode" == options ]];then
 test -x mg0/mg && test -x fair/bin/options || { echo 'configure CUDSS_ROOT when building';exit 3; }
fi
for f in "${files[@]}";do sha256sum -c "$f" >/dev/null;done
sha256sum publicsrc/task1/SHA256SUMS portable/compare9.* publicbench/{tables,bench}.py "${files[@]}" > "$d/input.sha256"
python3 -B portable/compare9.py "$d" "$mode"
