#!/bin/bash
source env.sh
ulimit -c 0
out=$1
[[ ! -e $out ]]
sha256sum --quiet -c planO/client.sha256
sha256sum --quiet -c planP/client.sha256
(cd publicsrc/task2;sha256sum --quiet -c SHA256SUMS)
python3 -B planlab/quality.py "$@"
sha256sum planlab/{quality.py,quality.sh,compare.py,stress.py} publicsrc/task2/SHA256SUMS planO/client planP/client >"$out/input.sha256"
