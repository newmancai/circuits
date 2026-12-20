#!/bin/bash
source env.sh
p=$1
out=$2
mkdir "$p" "$out"
for policy in scalar vector;do
  flag=
  [[ $policy == vector ]] && flag=-DALLOW_VECTOR
  g++ -std=c++17 -march=native -O3 -fopenmp -ffp-contract=off -I. $flag small/small.cpp -L. -lamd810 -lnd810 -o "$p/$policy"
done
sha256sum "$p"/{scalar,vector} > "$p/hashes"
tar -czf "$p/src.tgz" small/{small.cpp,plan.h,probe.sh}
export OMP_PLACES=cores OMP_PROC_BIND=close OMP_DYNAMIC=FALSE OMP_WAIT_POLICY=active
run(){
 local name=$1 opt=$2 order=$3 n=$4 dep=$5 gather=$6 fcost=$7 bcost=$8
 local fn="$out/$name--$opt--$order--$n--$dep--$gather--$fcost--$bcost.log"
 export OMP_NUM_THREADS=$n DEPENDENCIES=$dep GATHER_X=$gather FRONT_COST=$fcost BACK_COST=$bcost
 if timeout 30 taskset -c 32-$((31+n)) "$p/$opt" "$MTX_DIR/$name.mtx" "$n" "$order" static > "$fn" 2>&1; then
   echo "$fn $(tail -1 "$fn")"
 else echo "FAILED $fn $(tail -2 "$fn")";fi
}
for name in bcircuit rajat26;do
 for opt in scalar vector;do
  for dep in 1 0;do
   for gather in 1 0;do
     run "$name" "$opt" amd 16 $dep $gather 1400 2400
   done
  done
 done
 for order in amd sccamd metis sccnd red rednd;do
   for f in 1400 100 6000;do
     run "$name" scalar "$order" 16 1 1 $f $((2*f))
   done
 done
 for n in 4 8 12;do run "$name" scalar amd "$n" 1 1 1400 2400;done
done
echo FINISHED
