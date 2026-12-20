#!/usr/bin/env bash
set -euo pipefail
umask 077
export PYTHONDONTWRITEBYTECODE=1
source env.sh
tag=$1
test ! -e "$tag"
sha256sum --quiet -c single_cpu/compiled.sha256
python3 -B nextsp/install.py "$tag"
tree=fork47/ngspice-47
touch "$tree/src/main.c" "$tree/src/spicelib/devices/bsim4v5/b4v5ld.c"
make -C "$tree" -j10 >"$tag/build.log" 2>&1 || { grep -E 'error:|undefined reference' "$tag/build.log" |head -12; exit 1; }
cp "$tree/src/ngspice" "$tag/client"
sha256sum "$tag/client" >"$tag/client.sha256"
python3 -B "$tag/schema.py" "$tag/model.hpp"
g++ -std=c++17 -Wall -Wextra -O3 -ffp-contract=off -I"$tag" "$tag/driver.cpp" -l:libcrypto.so.3 -o "$tag/simulate"
sha256sum "$tag"/{client,simulate,driver.cpp,schema.py,model.hpp,fork.inc,cktop.c,niiter.c} nextsp/{control.inc,install.py,build.sh,physical.inc,channel.h,wire2.h,dispatch.inc,host.inc,bridge.inc,mesh.inc} >"$tag/build.sha256"
sha256sum nextsp/{guide.inc,recover.inc,reduce.inc,reduce.py} >>"$tag/build.sha256"
echo "$tag BUILT"
