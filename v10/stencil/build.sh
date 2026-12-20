#!/bin/bash
source env.sh
dst=$1
mode=$2
src=${3:-vdirect_obj}
s=${dst}_obj
mkdir "$s"
cp "$src"/*.inc "$src"/{wire.h,scalar.o,prune.py,dc.ispc,batch.ispc,active.json,layout.json,options,math.o,batch.o} "$s/"
python3 -B stencil/install.py "$s" "$mode"
sha256sum "$s"/*.{inc,ispc,o,h} "$s/prune.py" stencil/{install.py,observe.inc,build.sh} >"$s/vector.sha256"
bash stages/build.sh "$dst" "$s"
if [[ $mode == state || $mode == pairs ]];then bash stencil/finish.sh "$dst";fi
