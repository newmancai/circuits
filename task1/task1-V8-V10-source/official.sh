#!/bin/bash
source env.sh
out=$1
shift
case "$out" in ""|*/*|.*) echo "Use a new simple directory name";exit 2;;esac
mkdir "$out"
src=(assignment.h build.sh compile_refs.sh dependencies.sh direct.h engine.cuh env.sh input.inc kernels.cuh layout.h options.inc order.h pivot.h planner.h prepare.py reduce.h reference.cpp single.cuh solver.cu targets.csv test.inc inventory.csv panel_v10.cuh resources.cuh refine.cuh paired.inc cpu.cpp rhs.py build_reference.sh cohorts.txt sm_trace.cuh cost.h build_open.sh build_sm.sh closure.cpp condition.cpp fetch.py versions.txt matrices.sha256 sources.csv bench.py official.sh)
sha256sum "${src[@]}" > "$out/source.sha256"
tar -czf "$out/src.tgz" "${src[@]}"
bash build.sh > "$out/build.log" 2>&1 || { tail -15 "$out/build.log";exit 4; }
bash compile_refs.sh > "$out/refs.build" 2>&1 || { tail -15 "$out/refs.build";exit 4; }
bash build_open.sh > "$out/open.build" 2>&1 || { tail -15 "$out/open.build";exit 4; }
cp solver inspect ref08 ref10 v10_open cpu "$out/"
sha256sum "$out/solver" "$out/inspect" "$out/ref08" "$out/ref10" "$out/v10_open" "$out/cpu" libamd810.so libnd810.so "$CKTSO_DIR/libcktso.so" > "$out/binaries.sha256"
for exe in solver v10_open ref08 ref10 cpu;do
  echo "===$exe"
  ldd "$out/$exe"
done > "$out/libraries"
grep -m 32 DMMA code.sass > "$out/mma.sass"
python3 rhs.py
python3 bench.py "$out" "$@"
