#!/usr/bin/env bash
source env.sh
(cd publicsrc/task1;sha256sum -c SHA256SUMS >/dev/null)
export DEPS=$PWD/archives
export NGSPICE_DIR=$PWD/ngspice-47
bash dependencies.sh
mkdir -p pubklu
src=ngspice-47/src
files=()
for f in "$src"/maths/KLU/*.c;do
 case "$f" in */klusmp.c|*/klu_utils.c)continue;;esac
 files+=("$f")
done
gcc -O3 -fPIC -ffp-contract=off -I"$src/include" -shared "${files[@]}" -lm -o pubklu/libngklu.so >pubklu/build.log 2>&1 || { tail -12 pubklu/build.log;exit 2; }
g++ -O3 -std=c++17 -ffp-contract=off -I"$src/include" klu.cpp -Lpubklu -lngklu -o pubklu/klu
g++ -O3 -std=c++17 -ffp-contract=off verify_solution.cpp -o pubklu/verify
sha256sum klu.cpp input.inc paired.inc verify_solution.cpp pubklu/{klu,libngklu.so,verify} >pubklu/ready.sha256
if [[ -f "$CKTSO_DIR/libcktso.so" && -f "$CKTSO_DIR/cktso.h" ]];then
 g++ -O3 -std=c++17 -ffp-contract=off -I"$CKTSO_DIR" cpu.cpp -L"$CKTSO_DIR" -lcktso -lpthread -ldl -o cpu
 sha256sum cpu cpu.cpp >>pubklu/ready.sha256
fi
compile_dss(){
 local base=$1 soname=$2 src=$3 dst=$4
 local libs="$base/lib"
 if [[ ! -f "$libs/$soname" ]];then libs="$base/lib64";fi
 test -f "$libs/$soname"
 g++ -O3 -std=c++17 -ffp-contract=off -I. -I"$base/include" -I"$CUDA_HOME/include" "$src" -L"$libs" -L"$CUDA_HOME/lib64" -l:"$soname" -lcudart -Wl,-rpath,"$libs:$CUDA_HOME/lib64" -o "$dst"
}
if [[ -n "${CUDSS_ROOT:-}" ]];then
 mkdir -p mg0 xnetwork fair/bin
 python3 multi/cudss.py mg0
 python3 fair/generate.py fair/bin
 compile_dss "$CUDSS_ROOT" libcudss.so.1 mg0/mg.cpp mg0/mg
 compile_dss "$CUDSS_ROOT" libcudss.so.1 transfer/family.cpp xnetwork/family
 compile_dss "$CUDSS_ROOT" libcudss.so.1 fair/bin/options.cpp fair/bin/options
fi
if [[ -n "${CUDSS08_ROOT:-}" ]];then
 mkdir -p formal
 compile_dss "$CUDSS08_ROOT" libcudss.so.0 reference.cpp formal/ref08
fi
if [[ ! -e branch5/app.sha256 ]];then bash publicbench/build.sh branch5;fi
if [[ ! -e thin3/app.sha256 ]];then BACKEND=flat bash compact/build.sh thin3;fi
sha256sum -c thin3/app.sha256 >/dev/null
if [[ "${WITH_OPS:-1}" == 1 ]];then
 if [[ ! -e kernels0/cut.sha256 ]];then bash operators/library.sh kernels0;fi
 if [[ ! -e kernels5/app.sha256 ]];then bash publicbench/opbuild.sh kernels5;fi
fi
sha256sum -c branch5/app.sha256 >/dev/null
echo BUILD1_OK
