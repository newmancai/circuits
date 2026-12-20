#!/bin/bash
source env.sh
ulimit -c 0
ic=ext/ispc-v1.30.0-linux/bin/ispc
if [[ ! -e wide_ir ]];then
 mkdir wide_ir
 for n in 8 16;do
  if [[ $n == 8 ]];then src=vnative_obj;else src=vdirect_obj;fi
  for a in dc batch test;do
   "$ic" --target="avx512spr-x$n" --arch=x86-64 --opt=disable-fma --pic --enable-llvm-intrinsics --woff -O2 --emit-llvm-text -o "wide_ir/$n-$a.ll" "$src/$a.ispc" >"wide_ir/$n-$a.log" 2>&1 || { head "wide_ir/$n-$a.log";exit 2; }
  done
 done
 sha256sum wide_ir/*.ll vnative_obj/vector.sha256 vdirect_obj/vector.sha256 >wide_ir/ir.sha256
fi
sha256sum --quiet -c wide_ir/ir.sha256
for key in Q R T;do
 case "$key" in
  Q) n=8;bits=256;;
  R) n=8;bits=512;;
  T) n=16;bits=512;;
 esac
 s=width${key}_obj
 if [[ -e "$s/vector.sha256" ]];then sha256sum --quiet -c "$s/vector.sha256";continue;fi
 if [[ $n == 8 ]];then src=vnative_obj;else src=vdirect_obj;fi
 mkdir -p "$s"
 cp "$src"/*.inc "$src"/{wire.h,scalar.o,prune.py,dc.ispc,batch.ispc,test.ispc,active.json,layout.json,options,math.o,aligned.o,rename} "$s/"
 extra=()
 if [[ $n == 8 ]];then extra=(packet/half.c);fi
 for a in test batch dc;do
  python3 -B wide8/emit.py "wide_ir/$n-$a.ll" "$s/$a.o" "$bits" "$n"
  if [[ $a == test ]];then
   objcopy --redefine-syms="$s/rename" "$s/test.o" "$s/verify.o"
   gcc -std=gnu11 -O3 -march=native -ffp-contract=off -fno-math-errno -I"$s" -DTEST vecmath/valid.c "${extra[@]}" "$s/verify.o" "$s/aligned.o" -lm -o "$s/valid"
   "$s/valid" >"$s/check.log" || { cat "$s/check.log";exit 3; }
   tail -1 "$s/check.log"
  fi
 done
 if [[ $n == 8 ]];then
  gcc -std=gnu11 -O3 -march=native -ffp-contract=off -I"$s" -c packet/half.c -o "$s/wrap.o"
  ld -r "$s"/{batch,dc,wrap}.o -o "$s/partial.o"
 else
  ld -r "$s"/{batch,dc}.o -o "$s/partial.o"
 fi
 objcopy --redefine-syms="$s/rename" "$s/partial.o" "$s/strict.o"
 ld -r lvec1obj/batch.o "$s/strict.o" "$s/aligned.o" -o "$s/batch.o"
 sha256sum "$s"/{wire.h,scalar.o,batch.o,strict.o,batch.ispc,dc.ispc,prune.py,options} "$s"/*.inc wide8/{emit.py,build.sh} packet/half.c wide_ir/ir.sha256 >"$s/vector.sha256"
done
python3 -B wide8/inspect_code.py
echo WIDTH_OK
