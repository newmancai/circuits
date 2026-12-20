#!/usr/bin/env bash
source env.sh
d=${1:-rec47}
bash live/build.sh "$d"
tar -xzf live/decks.tgz -C "$d"
python3 live/upgrade.py "$d"
python3 live/x2bridge.py "$d"
python3 live/patch.py "$d/ngspice-47"
python3 live/suspend.py "$d" "$d"
python3 live/online.py "$d"
python3 sweep/patch.py "$d"
python3 reuse/install.py "$d"
make -C "$d/ngspice-47" -j10 >"$d/recompile.log" 2>&1 || { grep 'error:' "$d/recompile.log"|head;exit 5; }
cp "$d/ngspice-47/src/ngspice" "$d/coupled"
sha256sum "$d"/{orig,coupled} "$d"/ngspice-47/src/{maths/ni/niiter.c,spicelib/analysis/dctran.c,spicelib/devices/bsim4v5/b4v5ld.c} \
 live/{online.py,suspend.py,patch.py,live.inc,decks.tgz,x2bridge.py,upgrade.py,broker.cu} sweep/{patch.py,predict.inc} reuse/{install.py,build.sh,chord.inc,time.inc} > "$d/client.sha256"
echo FINISHED
