#!/usr/bin/env bash
source env.sh
v=$1
d=${2:-sim47}
python3 -B devices5/frontend.py "$v" "$d"
make -C "$d/ngspice-47" -j12 > "$v/link.log" 2>&1 || { grep -E 'error:|undefined reference|multiple definition' "$v/link.log" |head -15; exit 3; }
cp "$d/ngspice-47/src/ngspice" "$v/client"
sha256sum "$v"/client "$v"/vector.sha256 "$d"/ngspice-47/src/spicelib/devices/bsim4v5/{b4v5ld.c,mos5.inc} devices5/{model.inc,frontend.py,link.sh} > "$v/client.sha256"
echo FINISHED
