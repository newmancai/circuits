#!/bin/bash
set -euo pipefail
dest=$1
[[ "$dest" =~ ^[a-zA-Z][a-zA-Z0-9]*$ ]] || exit 2
outer="$PWD"
mtx="$MTX_DIR"
unset CKTSO_DIR NGSPICE_DIR DEPS MTX_DIR DSS_DIR
export OMP_NUM_THREADS=16
if [[ ! -f "$dest/build.sha256" ]];then
 mkdir "$dest"
 sha256sum -c formal/source.sha256 > "$dest/check"
 tar -cf - -T app/list.txt app/list.txt archives/ngspice-47.tar.gz archives/metis-5.1.0.tar.gz | tar -xf - -C "$dest"
 cd "$dest"
 sha256sum $(cat app/list.txt) app/list.txt > src.sha256
 tar -czf src.tgz -T app/list.txt app/list.txt
 taskset -c 14-15 bash run.sh build > build.log 2>&1 || { tail -22 build.log;exit 3; }
 sha256sum v10_{host,open,open_wide,gpu_solve,cpu_solve} lib{nd,amd}810.so > build.sha256
 source env.sh
 for exe in v10_{host,open,open_wide,gpu_solve,cpu_solve}; do echo "=== $exe";ldd "$exe";done > libraries
 if grep -Eiq 'cktso|cudss|libglu|not found' libraries;then echo "unexpected dependency";exit 4;fi
 echo BUILT
else
 cd "$dest"
 source env.sh
fi
export MTX_DIR="$mtx"
python3 app/check.py test "$outer"
