#!/bin/bash
# Diagnostic only. Measured timing tables come from the separate unprofiled jobs.
source env.sh
out=$1
reference=$2
mkdir "$out"
sha256sum -c "$reference/source.sha256" > "$out/source.check"
bash build_sm.sh > "$out/sample.build" 2>&1 || { tail -12 "$out/sample.build";exit 4; }
cp sampled "$out/"
cp "$reference/solver" "$out/solver"
sha256sum "$out/sampled" "$out/solver" > "$out/hashes"
ldd "$out/solver" > "$out/libraries"
bash fingerprint.sh "$reference" > "$out/fingerprint"
export OCC=1
unset GROUP ALT PORTFOLIO LIMIT KIND PIVOT_TOL QUOTA OWNER RES_CHUNK FORCE_IR NO_CHECK || true
idle(){
 test -z "$(nvidia-smi -i "$CUDA_VISIBLE_DEVICES" --query-compute-apps=pid --format=csv,noheader)" || { echo busy;exit 3; }
}
profile(){
 local c=$1 v=$2 tag=$3
 shift 3
 local stem="$out/$c-$v-$tag" f="$MTX_DIR/$c.mtx"
 if [[ ! -e "$f" ]];then f="mtx/$c.mtx";fi
 idle
 DUMP_PLAN="$stem.bin" env "$@" taskset -c 48-95 nsys profile --trace=cuda --cuda-graph-trace=node --sample=none --cpuctxsw=none -o "$stem" "$out/solver" "$f" "$v" auto 0 8 1 static > "$stem.log" 2>&1
 nsys stats --report cuda_gpu_kern_sum --format csv "$stem.nsys-rep" > "$stem.csv" 2>&1
 idle
 env "$@" taskset -c 48-95 "$out/sampled" "$f" "$v" auto 0 8 1 static > "$stem.sm" 2>&1
 echo "profiled $stem"
}
scope=${3:-both}
if [[ $scope == both || $scope == core ]];then
  for v in 10 9 8 7;do profile twotone "$v" main;done
  profile twotone 10 simple PORTFOLIO=0
  profile twotone 10 ungrouped GROUP=0
fi
if [[ $scope == both || $scope == other ]];then
  for c in ASIC_100k ASIC_100ks ASIC_680ks G2_circuit ASIC_680k;do profile "$c" 10 main;done
  profile ASIC_680k 10 unsplit RES_CHUNK=0
fi
date -u
