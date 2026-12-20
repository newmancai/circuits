#!/bin/bash
source env.sh
dir=$1
mkdir "$dir"
bash compile_refs.sh > "$dir/build.log" 2>&1 || { tail -12 "$dir/build.log";exit 4; }
cp ref10 ref08 "$dir/"
tar -czf "$dir/src.tgz" reference.cpp compile_refs.sh options.inc paired.inc cureplay.sh
export CUDSS_DETAILS=1
for c in twotone G2_circuit ASIC_680ks ASIC_100k;do
 f="$MTX_DIR/$c.mtx"
 for mode in graph stream;do
  test -z "$(nvidia-smi -i "$CUDA_VISIBLE_DEVICES" --query-compute-apps=pid --format=csv,noheader)" || { echo busy;exit 3; }
  stem="$dir/$c-$mode"
  setup=()
  if [[ $mode == graph ]];then setup=(CUDSS_GRAPH=1);fi
  if timeout 150 env PROFILE_ONE=1 "${setup[@]}" nsys profile --capture-range=cudaProfilerApi --capture-range-end=stop --trace=cuda --cuda-graph-trace=node --sample=none --cpuctxsw=none -o "$stem" "$dir/ref10" "$f" keep default > "$stem.log" 2>&1;then
    nsys stats --report cuda_gpu_kern_sum --format csv "$stem.nsys-rep" > "$stem.csv" 2>&1 || tail -4 "$stem.csv"
    echo "$stem done"
  else echo "FAIL $stem";tail -3 "$stem.log";fi
 done
done
date -u
