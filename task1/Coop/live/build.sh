#!/bin/bash
set -euo pipefail
d=$PWD/$1
archive=$PWD/archives/ngspice-47.tar.gz
mkdir -p "$d"
echo "894e649651f1838a14095e5a5439e7d3aa63e87ede14d283173fda4fcdef675f  $archive" | sha256sum -c -
if [[ ! -e "$d/orig" ]];then
 tar -xzf "$archive" -C "$d"
 (
  cd "$d/ngspice-47"
  CFLAGS="-O2 -ffp-contract=off" ./configure --without-x --without-readline --disable-debug --disable-openmp --disable-osdi --enable-klu --prefix="$d/prefix" >"$d/configure.log" 2>&1
  make -j"${JOBS:-8}" >"$d/make.log" 2>&1
  cp src/ngspice "$d/orig"
  "$d/orig" -v
 )
fi
if [[ "${2:-}" == instrument ]]; then
 python3 live/patch.py "$d/ngspice-47"
 make -C "$d/ngspice-47" -j"${JOBS:-8}" >"$d/update.log" 2>&1 || { tail -40 "$d/update.log";exit 2; }
 cp "$d/ngspice-47/src/ngspice" "$d/coupled"
 sha256sum "$1/orig" "$1/coupled" live/{build.sh,patch.py,live.inc} "$1/ngspice-47"/src/{maths/ni/niiter.c,spicelib/analysis/dctran.c} > "$d/build.sha256"
fi
echo FINISHED
