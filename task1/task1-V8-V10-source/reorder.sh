#!/bin/bash
source env.sh
out=$1
ref=$2
scope=${3:-both}
mkdir "$out"
sha256sum -c "$ref/source.sha256" > "$out/source.check"
python3 reorder_ref.py "$out/short.cpp"
lib="${DSS_DIR:-$MTX_DIR}/lib10/nvidia/cu13"
g++ -std=c++17 -O3 -ffp-contract=off -I. -I"$lib/include" -I"$CUDA_HOME/include" "$out/short.cpp" -L"$lib/lib" -L"$CUDA_HOME/lib64" -l:libcudss.so.1 -lcudart -Wl,-rpath,"$lib/lib:$CUDA_HOME/lib64" -o "$out/refx"
g++ -std=c++17 -O3 closure.cpp -o "$out/closure"
"$out/closure" --selftest
tar -czf "$out/adapter.tgz" reorder_ref.py reorder.sh "$out/short.cpp" closure.cpp reference.cpp options.inc paired.inc
export CUDSS_DETAILS=1
run(){
  local tag=$1 policy=$2
  shift 2
  local fn="$out/$c--$tag.log"
  test -z "$(nvidia-smi -i "$CUDA_VISIBLE_DEVICES" --query-compute-apps=pid --format=csv,noheader)" || { echo busy;exit 3; }
  if timeout 160 env "$@" taskset -c 48-95 "$out/refx" "$f" keep "$policy" > "$fn" 2>&1;then
    echo "$fn $(grep '^library' "$fn") $(tail -1 "$fn")"
  else echo "FAIL $fn $(tail -3 "$fn")";fi
}
if [[ $scope == both || $scope == structure ]];then
 for c in twotone ASIC_100k ASIC_100ks ASIC_680ks G2_circuit;do
    f="$MTX_DIR/$c.mtx"
    perms=()
    for v in 7 8 9 10;do
      if [[ $c != twotone && $v != 10 ]];then continue;fi
      name="$out/$c--v$v"
      DUMP_PERM="$name.bin" AUDIT=1 taskset -c 48-95 "$ref/inspect" "$f" "$v" auto 0 8 1 static > "$name.struct"
      perms+=("$name.bin")
    done
    if [[ $c == twotone ]];then
      for p in amd metis scc sccnd red rednd unpeeled;do
        name="$out/$c--$p"
        DUMP_PERM="$name.bin" AUDIT=1 taskset -c 48-95 "$ref/inspect" "$f" 10 "$p" 1280 8 1 static > "$name.struct"
        perms+=("$name.bin")
      done
    fi
    sha256sum "${perms[@]}" >> "$out/permutations.sha256"
    "$out/closure" "$f" "${perms[@]}" > "$out/$c.closure"
    run fixed default EXTERN_PQ="$out/$c--v10.bin"
 done
fi
if [[ $scope == both || $scope == lib ]];then
 for c in twotone ASIC_100k ASIC_100ks ASIC_680ks G2_circuit rajat13 rajat26 rajat27 add32 bcircuit;do
    f="$MTX_DIR/$c.mtx"
    for order in amd nd;do run "$order" "$order" CUDSS_GRAPH=1;done
    if [[ $c == twotone ]];then
       for order in btf colamd;do run "$order" "$order" MATCH_NONE=1;done
       run match default CUDSS_GRAPH=1 ACC_METHOD=match
       run no-match default CUDSS_GRAPH=1 MATCH_NONE=1
    fi
 done
fi
date -u
