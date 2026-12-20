#!/usr/bin/env bash
source env.sh
v=$1
t=$2
exact=$3
src=${4:-fork47}
s=${v}_obj
mkdir "$s"
cp "$t"/*.inc "$t"/{wire.h,scalar.o,prune.py,dc.ispc,batch.ispc,active.json,layout.json,options,math.o} "$s/"
for a in wire.h guard.inc active.json layout.json;do cmp "$t/$a" "$exact/$a";done
nm -g --defined-only "$exact/batch.o" |awk '$3 ~ /^batch/ {print $3,$3}' |sed 's/ batch8/ exactTR/g;s/ batchDC/ exactDC/g' >"$s/rename"
if [[ "${ALIGNED_MATH:-0}" == 1 ]];then
 bash compat/test.sh "$s"
 width=${LANES:-16}
 inner="$t/batch.o"
 if [[ $width == 8 ]];then
  ic=ext/ispc-v1.30.0-linux/bin/ispc
  for a in batch dc;do
   "$ic" --target=avx512spr-x8 --arch=x86-64 --opt=disable-fma --pic --woff -O2 -o "$s/w$a.o" "$s/$a.ispc" >"$s/w$a.log" 2>&1 || { head -10 "$s/w$a.log";exit 3; }
  done
  ld -r "$s/wbatch.o" "$s/wdc.o" -o "$s/eight.o"
  inner="$s/eight.o"
 else test "$width" == 16;fi
 printf 'eval_exp aligned_exp%s\neval_log aligned_log%s\n' "$width" "$width" >>"$s/rename"
 objcopy --redefine-syms="$s/rename" "$inner" "$s/strict.o"
 ld -r "$t/batch.o" "$s/strict.o" "$s/aligned.o" -o "$s/batch.o"
else
 objcopy --redefine-syms="$s/rename" "$exact/batch.o" "$s/strict.o"
 ld -r "$t/batch.o" "$s/strict.o" -o "$s/batch.o"
fi
python3 -B engine/policy.py "$s"
if [[ ${LANES:-16} == 8 ]];then python3 -B study/width.py "$s";fi
sha256sum "$s"/{wire.h,scalar.o,batch.o,prune.py,layout.json,active.json,options} "$s"/*.inc engine/{policy.py,risk.inc,fallback.inc,ground.inc,hybrid.sh} > "$s/vector.sha256"
export H2_FALLBACK=1
bash engine/build.sh "$v" "$src" "$s" vector
sha256sum "$src"/ngspice-47/src/spicelib/devices/bsim4v5/{b4v5cvtest,b4v5ask}.c "$src"/ngspice-47/src/maths/ni/niiter.c > "$v/fields.sha256"
grep -q H2_STRICT_RETRY "$v/fork.inc"
echo FINISHED
