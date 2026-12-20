#!/bin/bash
source env.sh
out=$1
mkdir "$out"
g++ -std=c++17 -march=native -O3 -fopenmp -ffp-contract=off -I. small/small.cpp -L. -lamd810 -lnd810 -o "$out/host"
python3 - "$out" <<'PY'
from pathlib import Path as P
import sys
s=P('cpu.cpp').read_text()
key='    OK(CKTSO_Analyze('
assert s.count(key)==1
s=s.replace(key,'    if(getenv("CPU_ORD"))ip[2]=atoi(getenv("CPU_ORD"));\n'+key)
(P(sys.argv[1])/'ordered.cpp').write_text(s)
PY
g++ -std=c++17 -O3 -fopenmp -ffp-contract=off -I. -I"$CKTSO_DIR" "$out/ordered.cpp" -L"$CKTSO_DIR" -lcktso -o "$out/compare"
sha256sum "$out"/{host,compare} > "$out/hashes"
tar -czf "$out/src.tgz" small/{build.sh,small.cpp,plan.h} "$out"/ordered.cpp
echo BUILT
