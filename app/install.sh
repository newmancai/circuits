#!/usr/bin/env bash
# One project-local install for both modes. No elevated privileges.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
export PATH="${CUDA_HOME:-/usr/local/cuda}/bin:$PATH"
src=work/ngspice-47
lu=task1/V10X2-starter
mkdir -p work/bin
bash v11/build.sh stock
sed '/^int main(/,$d' "$lu/verify_solution.cpp" > work/bin/reader.hpp
g++ -std=c++17 -O3 -ffp-contract=off -Iwork/bin -I"$src/src/include" app/klu.cpp \
  -Wl,--start-group "$src/src/maths/KLU/.libs/"libKLU{_real,}.a -Wl,--end-group -lm -o work/bin/klu
g++ -std=c++17 -O3 -ffp-contract=off "$lu/verify_solution.cpp" -o work/bin/verify
if [[ -f archives/H200-SPICE-Task2-Run.zip ]];then
    if [[ ! -d work/fastsrc ]];then
        python3 -B restore.py archives/H200-SPICE-Task2-Run.zip work/fastsrc
    fi
    cores=$(python3 -c 'import os; c=sorted(os.sched_getaffinity(0)); print(next((f"{i}-{i+15}"for i in c if i+15 in c and set(range(i,i+16)).issubset(c)),""))')
    if [[ -n $cores ]] && grep -qw avx512f /proc/cpuinfo; then
        (cd work/fastsrc && CPUS=$cores bash go.sh build cpu)
    else
        echo "Using generic Datasweep support on this CPU allocation."
    fi
fi
if [[ ${1:-} == --cpu-only ]] || ! command -v nvcc >/dev/null; then echo "CPU installation ready"; exit 0; fi
if [[ ! -x work/service-compact || ! -x work/client-compact ]] || ! sha256sum --quiet -c work/build-compact.sha256; then
    bash v11/build.sh compact
fi
if [[ -f archives/metis-5.1.0.tar.gz ]]; then
    (cd "$lu" && sha256sum --quiet -c x2src.sha256)
    (export DEPS=$PWD/archives NGSPICE_DIR=$PWD/$src CKTSO_DIR=$PWD/work/bin
     cd work/bin
     bash "../../$lu/dependencies.sh")
    nvcc -std=c++17 -O3 -arch=sm_90 -lineinfo -DNO_CKTSO \
      -Xcompiler=-fopenmp,-ffp-contract=off -I"$lu/x2src" "$lu/x2src/solve.cu" \
      -Lwork/bin -lamd810 -lnd810 -lgomp -Xlinker -rpath -Xlinker '$ORIGIN' -o work/bin/x2
    echo "X2 solver installed"
else
    echo "Standalone matrices will use CPU KLU. Add the METIS archive for the X2 backend."
fi
echo "Installation ready"
