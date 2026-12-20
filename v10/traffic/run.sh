#!/bin/bash
source env.sh
for f in arrival1 ready1;do sha256sum --quiet -c "$f/client.sha256";done
(cd publicsrc/task2;sha256sum --quiet -c SHA256SUMS)
ulimit -c 0
python3 -B traffic/run.py "$@"
sha256sum traffic/*.{py,sh} arrival/{run.py,patch.py} ready1/client arrival1/client fork47/orig publicsrc/task2/SHA256SUMS >"$1/input.sha256"
