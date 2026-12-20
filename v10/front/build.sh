#!/usr/bin/env bash
source env.sh
v=$1
d=${2:-fork47}
t=${3:-vmos6}
a=${v}vec
mkdir "$a"
for f in "$t"/*.inc "$t"/{scalar.o,batch.o,wire.h,vector.sha256,prune.py,math.o,active.json,layout.json,options};do
 if test -f "$f";then cp "$f" "$a"/;fi
done
p=$v/deck
bash devices5/link.sh "$a" "$d"
bash front/compile.sh "$d" "$v" enable
mkdir "$p" "$v/rows"
python3 -B front/plan.py "$p"
(cd "$p";H2_BIND_IN=input.plan H2_DUMP_ROWS=../rows ../client -n -b -r check.raw 001.sp >check.log 2>&1)
sha256sum front/{master.inc,plan.py,build.sh} "$a"/{scalar.o,batch.o,mos5.inc} "$v"/rows/*.tsv > "$v/new.sha256"
if [[ -d bind0 ]];then
 for f in bind0/*.tsv;do
  cmp "$f" "$v/rows/${f##*/}" || { diff -u "$f" "$v/rows/${f##*/}"|head -7;exit 3; }
 done
fi
echo FINISHED
