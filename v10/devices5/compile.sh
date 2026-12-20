#!/bin/bash
source env.sh
d=$1
mkdir -p "$d"
python3 -B devices5/base.py "$d"
python3 -B devices5/vector.py "$d"
if [[ -n "${VOPT:-}" ]]; then python3 -B devices5/tune.py "$d";fi
ic=ext/ispc-v1.30.0-linux/bin/ispc
"$ic" --version |head -1
gcc -std=gnu11 -O3 -fno-math-errno -ffp-contract=off -march=native -fPIC -c "$d/scalar.c" -o "$d/scalar.o" > "$d/scalar.log" 2>&1 || { head -12 "$d/scalar.log";exit 4; }
"$ic" --target="${ISPC_TARGET:-avx512skx-x8}" --arch=x86-64 --opt=disable-fma --pic --woff -O2 -h "$d/batch.h" -o "$d/batch.o" "$d/batch.ispc" >"$d/ispc.log" 2>&1 || { head -26 "$d/ispc.log";exit 5; }
nm -u "$d/batch.o"|head -15
sha256sum "$d"/{scalar.o,batch.o,scalar.c,batch.ispc,layout.json,step.cuh,model.cuh,wire.h} "$d"/*.inc devices5/{compile.sh,base.py,vector.py} devices/project.py >"$d/vector.sha256"
for part in math.o vecmath.c prune.py options active.json;do
 if [[ -f "$d/$part" ]];then sha256sum "$d/$part" >>"$d/vector.sha256";fi
done
echo FINISHED
