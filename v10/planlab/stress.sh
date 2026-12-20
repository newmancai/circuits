#!/usr/bin/env bash
source env.sh
d=$1
mkdir "$d"
(cd publicsrc/task2;sha256sum --quiet -c SHA256SUMS)
files=(planlab/*.{py,sh,inc,json} publicsrc/task2/SHA256SUMS fork47/orig cohort1/client)
for p in planK planF planG planH planN planO planP planQ planR planS; do
 if [[ -f $p/client.sha256 ]];then sha256sum --quiet -c "$p/client.sha256";files+=("$p/client");fi
done
sha256sum "${files[@]}" > "$d/input.sha256"
ulimit -c 0
python3 -B planlab/stress.py "$@"
