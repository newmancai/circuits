#!/bin/bash
source env.sh
d=$1
mkdir "$d"
for p in cohort1 field1 field2 field3;do
 if [[ -f $p/client.sha256 ]];then sha256sum -c "$p/client.sha256" >/dev/null;fi
done
(cd publicsrc/task2;sha256sum --quiet -c SHA256SUMS)
sha256sum portable/compare100.py fieldlab/*.{py,sh,inc,json} publicsrc/task2/SHA256SUMS fork47/orig cohort1/client field{1,2,3}/client > "$d/input.sha256"
python3 -B fieldlab/compare.py "$@"
