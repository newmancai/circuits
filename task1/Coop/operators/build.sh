#!/bin/bash
source env.sh
d=$1
sha256sum -c x2src.sha256 >/dev/null
sha256sum -c "$d/cut.sha256"
python3 operators/graft.py "$d"
sha256sum operators/{graft.py,build.sh,ops.cuh,replay.inc} x2src.sha256 "$d"/src/* > "$d/input.sha256"
nvcc -std=c++17 -O3 -arch=sm_90 -lineinfo -DNO_CKTSO -Xcompiler=-fopenmp,-ffp-contract=off -I"$d/src" "$d/src/v.cu" "$d/lib.o" -L. -lamd810 -lnd810 -lgomp -lcublas -o "$d/test" > "$d/build" 2>&1 || { tail -24 "$d/build";exit 3; }
ldd "$d/test" > "$d/libs"
sha256sum "$d/test" "$d/libs" > "$d/app.sha256"
if grep -iqE 'libglu|libcudss|libcktso|not found' "$d/libs";then exit 6;fi
cuobjdump -sass "$d/test" | awk '/Function :/{s=$3} /DMMA/{cnt[s]++} END{for (i in cnt)print cnt[i],i}' > "$d/mma"
echo FINISHED
