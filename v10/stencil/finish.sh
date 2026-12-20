#!/bin/bash
source env.sh
dst=$1
src=fork47/ngspice-47
python3 -B stencil/ni.py
make -C "$src" -j12 >"$dst/finish.log" 2>&1 || { grep -E 'error:|undefined reference' "$dst/finish.log" |head -10;exit 2; }
cp "$src/src/ngspice" "$dst/client"
cp "$src/src/maths/ni/niiter.c" "$dst/"
sha256sum "$dst"/{niiter.c,client,main.c,fork.inc,klusmp.c} "${dst}Origin"/client.sha256 stages/{gate.inc,install.py,build.sh} stencil/{ni.py,state.inc,install.py,finish.sh,build.sh} >"$dst/client.sha256"
sha256sum stencil/pairs.py >>"$dst/client.sha256"
echo STATE_OK
