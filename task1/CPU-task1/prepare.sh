#!/usr/bin/env bash
set -euo pipefail
umask 077
tar xzf common.tgz
tar xzf libs.tgz
for pkg in debs/*.deb; do dpkg-deb -x "$pkg" vendor; done
echo "7b81f5d2e034637b187ca58666878c4e8889988a78e39e0b6ee92e846568f660  mkl.whl" |sha256sum -c -
python3 - <<'PY'
import zipfile,pathlib,shutil
with zipfile.ZipFile('mkl.whl') as z:
 for f in z.namelist():
  if f.endswith(('libmkl_rt.so.2','libmkl_core.so.2','libmkl_gnu_thread.so.2','libmkl_sequential.so.2','libmkl_intel_lp64.so.2','libmkl_avx2.so.2','libmkl_avx512.so.2','libmkl_def.so.2','libmkl_mc3.so.2','LICENSE.txt')):
   with z.open(f) as a,open(pathlib.Path(f).name,'wb') as b:shutil.copyfileobj(a,b)
PY
matrix_dir="${1:?matrix directory}"
for f in $(awk '{print $2}' matrices.sha256);do ln -s "$matrix_dir/$f" "$f";done
sha256sum -c matrices.sha256
src=ngspice-47/src
files=()
for f in "$src"/maths/KLU/*.c; do
 case "$f" in */klusmp.c|*/klu_utils.c) continue;; esac
 files+=("$f")
done
gcc -O3 -fPIC -ffp-contract=off -I"$src/include" -shared "${files[@]}" -lm -o libngklu.so
{ hostname; date -u; lscpu; gcc --version; sha256sum *.so* debs/*; uptime; } > environment.txt
source paths.sh
ls "$v"/libdmumps*;ldd "$v"/libdmumps_seq-5.6.so|grep 'not found' || true
ls libmkl*
