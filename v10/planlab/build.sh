#!/usr/bin/env bash
source env.sh
v=$1
mode=$2
obj=${3:-align1_obj}
d=fork47/ngspice-47
# Recompile from immutable member files, not from the last patched binary.
if [[ ! -e $v && ! -e ${v}Base ]]; then
 H2_DC_FORK=1 H2_FALLBACK=1 bash engine/build.sh "${v}Base" fork47 "$obj" vector
else echo 'output path exists';exit 2;fi
mkdir "$v"
cp "$d/src/maths/KLU/klusmp.c" "$v/orig.c"
python3 -B planlab/attach.py "$v" "$mode"
cp "$v/installed.c" "$d/src/maths/KLU/klusmp.c"
make -C "$d" -j12 > "$v/make.log" 2>&1 || { grep -E 'undefined reference|error:' "$v/make.log"|head -16;exit 2; }
cp "$d/src/ngspice" "$v/client"
cp "$d/src"/{main.c,fork.inc} "$v/"
sha256sum "$v"/{client,installed.c,orig.c,main.c,fork.inc} planlab/{build.sh,attach.py} "$obj"/vector.sha256 > "$v/client.sha256"
echo PLAN_OK
