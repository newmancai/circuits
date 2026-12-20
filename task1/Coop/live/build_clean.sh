#!/usr/bin/env bash
# Build pristine CPU executable and an independent online CUDA service.
set -euo pipefail
d=${1:-online47}
[[ "$d" =~ ^[a-zA-Z0-9_-]+$ ]] || exit 2
sha256sum -c x2src.sha256 >/dev/null
bash live/build.sh "$d"
tar -xzf live/decks.tgz -C "$d"
python3 live/upgrade.py "$d"
python3 live/x2bridge.py "$d"
python3 live/patch.py "$d/ngspice-47"
python3 live/suspend.py "$d" "$d"
python3 live/online.py "$d"
make -C "$d/ngspice-47" -j"${JOBS:-8}" >"$d/recompile.log" 2>&1 || { tail -25 "$d/recompile.log";exit 5; }
cp "$d/ngspice-47/src/ngspice" "$d/coupled"
nvcc -std=c++17 -O3 -arch=sm_90 -lineinfo -DNO_CKTSO -Xcompiler=-fopenmp,-ffp-contract=off -Ix2src "$d/online.cu" -L. -lamd810 -lnd810 -lgomp -o "$d/online" > "$d/build-online" 2>&1 || { head -20 "$d/build-online";exit 3; }
ldd "$d/online" >"$d/libs"
if grep -iqE 'libglu|libcudss|libcublas|libcktso|not found' "$d/libs";then exit 6;fi
sha256sum "$d"/{online.cu,service.cu,orig,coupled,online,libs} "$d"/ngspice-47/src/{maths/ni/niiter.c,spicelib/analysis/dctran.c} \
 live/{online.py,suspend.py,build_clean.sh,patch.py,live.inc,decks.tgz,x2bridge.py,upgrade.py,broker.cu,share.py,joint.py,experiment.py,compare.py} > "$d/ready.sha256"
echo FINISHED
