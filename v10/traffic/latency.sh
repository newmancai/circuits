#!/bin/bash
source env.sh
for f in arrival1 ready2;do sha256sum --quiet -c "$f/client.sha256";done
(cd publicsrc/task2;sha256sum --quiet -c SHA256SUMS)
ulimit -c 0
list=stock,pin,queue,cut,join,adapt,age,credit,bound,hybrid,ageDC,creditDC,boundDC,hybridDC
python3 -B traffic/run.py "$1" "$2" "$3" "${4:-$list}" ready2
sha256sum traffic/*.{py,sh} arrival/{run.py,patch.py} ready2/client arrival1/client fork47/orig publicsrc/task2/SHA256SUMS >"$1/input.sha256"
