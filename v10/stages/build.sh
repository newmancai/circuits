#!/bin/bash
source env.sh
v=$1
src=${2:-vdirect_obj}
bash planlab/build.sh "${v}Origin" plain+tri "$src"
mkdir "$v"
python3 -B stages/install.py
d=fork47/ngspice-47
touch "$d/src/main.c"
make -C "$d" -j12 >"$v/make.log" 2>&1 || { grep -e 'error:' -e 'undefined reference' "$v/make.log"|head -12;exit 2; }
cp "$d/src/ngspice" "$v/client"
cp "$d/src"/{main.c,fork.inc,maths/KLU/klusmp.c} "$v/"
sha256sum "$v"/{main.c,fork.inc,klusmp.c,client} stages/{gate.inc,install.py,build.sh} "${v}Origin"/client.sha256 >"$v/client.sha256"
echo STAGE_OK
