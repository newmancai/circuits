#!/usr/bin/env bash
source env.sh
v=arrival1
d=fork47/ngspice-47
# Recreate the strict base, even if an optional model experiment ran last.
export H2_DC_FORK=1 H2_FALLBACK=1
[[ ! -e $v ]] && [[ -f cohort1/client ]] || { echo 'need fresh directory and cohort1';exit 2; }
bash engine/build.sh arrivalBase fork47 align1_obj vector
cmp cohort1/fork.inc arrivalBase/fork.inc
mkdir "$v"
python3 -B arrival/patch.py "$d/src/fork.inc"
touch "$d/src/main.c"
make -C "$d" -j12 >"$v/make.log" 2>&1 || { tail -20 "$v/make.log";exit 2; }
cp "$d/src/ngspice" "$v/client"
cp "$d/src"/{main.c,fork.inc} "$v/"
sha256sum "$v"/{client,main.c,fork.inc} arrival/{build.sh,patch.py} arrivalBase/client >"$v/client.sha256"
echo GATE_OK
