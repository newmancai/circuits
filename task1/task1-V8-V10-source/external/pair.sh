#!/bin/bash
source env.sh
out=$1
base=$2
ref=$3
if [[ ! -f "$out/checks" ]];then
 mkdir "$out"
 python3 - "$out" "$base" <<'PY'
from pathlib import Path as P
import sys
s=P(sys.argv[2],'cpu.cpp').read_text()
assert s.count('cols<=64')==1
P(sys.argv[1],'gen.cpp').write_text(s.replace('cols<=64','cols<=256'))
PY
 g++ -std=c++17 -O3 -fopenmp -ffp-contract=off -I. -I"$CKTSO_DIR" "$out/gen.cpp" -L"$CKTSO_DIR" -lcktso -o "$out/gen"
 sha256sum "$out/gen" "$out/gen.cpp" external/{pair.sh,physical.py} > "$out/checks"
fi
sha256sum -c "$out/checks"
python3 external/physical.py "$out" "$base" "$ref"
