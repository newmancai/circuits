#!/bin/bash
source env.sh
d=$1
src=$2
mkdir "$d"
sha256sum -c pubklu/ready.sha256 >/dev/null
python3 -B reuse/scale.py
sha256sum "$src"/*.csc pubklu/{libngklu.so,ready.sha256} reuse/{cross.cpp,scale.py,measured.sh,measured.cpp} >"$d/input.sha256"
g++ -Wall -Wformat=2 -O3 -std=c++17 -ffp-contract=off -Inupub/ngspice-47/src/include reuse/measured.cpp -Lpubklu -lngklu -o "$d/cross"
export LD_LIBRARY_PATH="$PWD/pubklu:$LD_LIBRARY_PATH"
"$d/cross" "$src" 100 >"$d/pairs.csv"
wc -l "$d/pairs.csv"
gzip -n "$d/pairs.csv"
sha256sum "$d/cross" "$d/pairs.csv.gz" >"$d/output.sha256"
echo FINISHED
