#!/usr/bin/env bash
set -eu -o pipefail
cd "$(dirname "$0")"
umask 077
export CUDA_HOME="${CUDA_HOME:-/usr/local/cuda}"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
mkdir -p logs
nvidia-smi --query-gpu=index,name,memory.used,utilization.gpu,driver_version --format=csv > logs/env
"$CUDA_HOME/bin/nvcc" --version >> logs/env
hostname >> logs/env
python3 - <<'PY'
import csv,hashlib,tarfile,shutil
with tarfile.open('inputs.tar') as outer:
 for row in csv.DictReader(open('sources.csv')):
  n=row['case']
  f=outer.extractfile(n+'.tar.gz')
  assert hashlib.sha256(f.read()).hexdigest()==row['sha256']
  f.seek(0)
  with tarfile.open(fileobj=f,mode='r:gz') as t,open(n+'.mtx','wb') as g:shutil.copyfileobj(t.extractfile(n+'/'+n+'.mtx'),g)
PY
build(){
  ver="$1"; whl="$2"; hash="$3"; soname="$4"
  echo "$hash  $whl"|sha256sum -c -
  python3 -m zipfile -e "$whl" "lib$ver"
  path="$PWD/lib$ver/nvidia/cu13"
  g++ -O3 -ffp-contract=off -std=c++17 -I"$CUDA_HOME/include" -I"$path/include" bench.cpp -L"$path/lib" -L"$CUDA_HOME/lib64" -l:"$soname" -lcudart -Wl,-rpath,"$path/lib:$CUDA_HOME/lib64" -o "bench$ver"
  ldd "./bench$ver" >> logs/env
}
build 08 dss08.whl c203d28a015f3184dbcd13581cad03c06a7ce4501692794f2a8b70fc56a376c9 libcudss.so.0
run(){
  log="logs/$1-$2-$3-$4-$5.log"
  if timeout 100 "./bench$1" "$2.mtx" "$3" "$4" > "$log" 2>&1;then echo "$log PASS"; else echo "$log FAIL";tail -4 "$log";fi
}
all="G2_circuit ASIC_100k rajat13 add32 rajat27 bcircuit rajat26 twotone ASIC_100ks ASIC_680ks"
for i in 1 2 3;do
 for n in $all;do run 08 "$n" keep default "$i";done
done
for n in ASIC_100k ASIC_680ks twotone rajat13 rajat26 rajat27;do run 08 "$n" drop default 1;done
if [[ -f dss10.whl ]]; then
 build 10 dss10.whl eabe9dbbc0181b73d2cd36685a0bdfd9f088e8aa11b975519a4553e972240a15 libcudss.so.1
 for n in $all;do run 10 "$n" keep default 1;done
fi
for ord in amd nd btf colamd;do
 for n in G2_circuit ASIC_100k;do run 08 "$n" keep "$ord" 1;done
done
echo FINISHED
