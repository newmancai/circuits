#!/usr/bin/env bash
source env.sh
d=$1
v=$2
mkdir "$v"
python3 -B front/compile.py "$d" "${@:3}"
make -C "$d/ngspice-47" -j12 >"$v/make.log" 2>&1 || { grep -E 'error:|undefined reference' "$v/make.log"|head -10;exit 5; }
cp "$d/ngspice-47/src/ngspice" "$v/client"
cp "$d"/ngspice-47/src/{main.c,fork.inc} "$v"/
sha256sum "$v"/{client,main.c,fork.inc} front/{bind.inc,compile.py,compile.sh} >"$v/client.sha256"
echo FINISHED
