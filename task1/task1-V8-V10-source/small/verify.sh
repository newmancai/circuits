#!/bin/bash
source env.sh
p=$1
ref=$2
out=$3
if [[ ! -f "$p/builds" ]];then
  mkdir "$p"
  bash small/standalone.sh "$p/host"
  files=(small/{standalone.sh,small.cpp,plan.h,validate.py,verify.sh} dispatch.py)
  sha256sum "${files[@]}" > "$p/inputs"
  tar -czf "$p/src.tgz" "${files[@]}"
  sha256sum "$p/host" > "$p/builds"
fi
python3 small/validate.py "$p" "$ref" "$out"
