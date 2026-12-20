#!/usr/bin/env bash
set -euo pipefail
umask 077
export PYTHONDONTWRITEBYTECODE=1
root=$PWD
tree=$root/work/ngspice-47
src=$root/archives/ngspice-47.tar.gz
mkdir -p work
echo "894e649651f1838a14095e5a5439e7d3aa63e87ede14d283173fda4fcdef675f  $src" | sha256sum -c -
if [[ ! -e work/orig ]]; then
 test ! -d "$tree"
 tar -xzf "$src" -C work
 ( cd "$tree"
 CFLAGS="-O2 -ffp-contract=off" ./configure --without-x --without-readline --disable-debug --disable-openmp --disable-osdi --enable-klu --prefix="$root/work/prefix" > ../configure.log 2>&1
 make -j16 > ../make.log 2>&1
 cp src/ngspice ../orig
 cp src/spicelib/devices/bsim4v7/b4v7ld.c ../b4v7ld.orig
 ../orig -v
 )
fi
if [[ ${1:-all} == stock ]]; then exit 0;fi
suffix=
if [[ ${1:-all} == compact ]]; then suffix=-compact; fi
python3 -B v11/generate.py ${suffix:+--compact}
make -C "$tree" -j12 > work/update.log 2>&1 || { grep -n 'error:' work/update.log|head -20; exit 2; }
cp "$tree/src/ngspice" "work/client$suffix"
if [[ ${1:-all} == cpu ]]; then exit 0;fi
nvcc -std=c++17 -O3 -arch=sm_90 --fmad=false --prec-div=true --prec-sqrt=true -Xptxas=-v -Iwork -Iv11 v11/service.cu -o "work/service$suffix" -Xcompiler=-pthread >work/service.log 2>&1 || { tail -30 work/service.log; exit 3; }
sha256sum work/orig "work/client$suffix" "work/service$suffix" v11/{service.cu,build.sh,generate.py,protocol.h,client.inc} >"work/build$suffix.sha256"
tail -6 work/service.log
