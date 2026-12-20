#!/bin/bash
source env.sh
v=ready1
d=fork47/ngspice-47
bash stencil/build.sh readyBase pairs vdirect_obj
mkdir "$v"
python3 -B traffic/patch.py "$d/src/fork.inc"
touch "$d/src/main.c"
make -C "$d" -j12 >"$v/make.log" 2>&1 || { grep -E 'error:|undefined reference' "$v/make.log"|head -10;exit 2; }
cp "$d/src/ngspice" "$v/client"
cp "$d/src"/{main.c,fork.inc} "$v/"
sha256sum "$v"/{main.c,fork.inc,client} traffic/{patch.py,build.sh} arrival/patch.py readyBase/client.sha256 > "$v/client.sha256"
echo READY_QUEUE_OK
