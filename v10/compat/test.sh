#!/bin/bash
source env.sh
d=$1
mkdir -p "$d"
flags=(-O3 -march=native -std=gnu11 -fno-math-errno -ffp-contract=off -fPIC)
gcc "${flags[@]}" -c compat/arm/exp_data.c -o "$d/table1.o"
gcc "${flags[@]}" -c compat/arm/log_data.c -o "$d/table2.o"
for f in fused split;do
 extra=()
 if [[ $f == split ]];then extra=(-DSEPARATE_SHIFT);fi
 gcc "${flags[@]}" "${extra[@]}" -DH2_MATH_TEST compat/kernels.c "$d/table1.o" "$d/table2.o" -lm -o "$d/$f"
 echo "$f"
 if ! "$d/$f" > "$d/$f.log";then
  if [[ $f == fused ]];then cat "$d/$f.log";echo 'FMA does not match the local scalar library';exit 4;fi
 fi
 cat "$d/$f.log"
done
gcc "${flags[@]}" -c compat/kernels.c -o "$d/math_unit.o"
ld -r "$d/math_unit.o" "$d/table1.o" "$d/table2.o" -o "$d/aligned.o"
sha256sum compat/kernels.c compat/arm/* "$d"/{fused.log,split.log,aligned.o} >"$d/math.sha256"
echo FINISHED
