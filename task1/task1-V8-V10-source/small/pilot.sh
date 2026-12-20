#!/bin/bash
source env.sh
p=$1
out=$2
bash small/build.sh "$p"
mkdir "$out"
export OMP_PLACES=cores OMP_PROC_BIND=close OMP_DYNAMIC=FALSE OMP_WAIT_POLICY=active
for name in add32 rajat13 rajat26 rajat27 bcircuit;do
 f="$MTX_DIR/$name.mtx"
 for n in 8 16 4;do
   export OMP_NUM_THREADS=$n
   for variant in amd red;do
      fn="$out/$name--$variant--$n.log"
      if timeout 80 taskset -c 32-$((31+n)) "$p/host" "$f" "$n" "$variant" static > "$fn" 2>&1;then echo "$fn $(tail -1 "$fn")"
      else echo "FAILED $fn $(tail -2 "$fn")";fi
   done
   if [[ $n == 16 ]];then
      for order in 0 1 3 6 9;do
         fn="$out/$name--ck$order--$n.log"
         if timeout 80 env CPU_ORD=$order taskset -c 32-47 "$p/compare" "$f" "$n" split > "$fn" 2>&1;then echo "$fn $(tail -1 "$fn")"
         else echo "FAILED $fn $(tail -2 "$fn")";fi
      done
   fi
 done
done
echo FINISHED
