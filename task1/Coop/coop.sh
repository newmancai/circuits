#!/usr/bin/env bash
# Portable launchers. Device selection belongs to the caller and is never reset.
set -euo pipefail
root=$(cd -- "$(dirname -- "$0")" && pwd -P)
export CUDA_HOME=${CUDA_HOME:-/usr/local/cuda}
export PATH="$CUDA_HOME/bin:$PATH"
export LD_LIBRARY_PATH="$root:$CUDA_HOME/lib64:${LD_LIBRARY_PATH:-}"
export OMP_NUM_THREADS=${FRONT_THREADS:-16} OMP_DYNAMIC=FALSE OPENBLAS_NUM_THREADS=1
export FRONT_THREADS=$OMP_NUM_THREADS
unset PYTHONOPTIMIZE
function coop_usage(){
 cat <<'HELP'
bash coop.sh check
bash coop.sh build [lu|operators|spice|all]
bash coop.sh extract
bash coop.sh bench N A.mtx [static|perturb|scaled]
bash coop.sh solve N A.mtx B.mtx X.mtx
bash coop.sh verify A.mtx B.mtx X.mtx
bash coop.sh pool N A.mtx [jobs] [static|dynamic]
bash coop.sh kernels A.mtx
bash coop.sh spice NEWDIR [--decks 16 --budget 8 --gpus 1,2,4 --serial --reps 1]
bash coop.sh build-cu /path/to/nvidia/cu13
bash coop.sh cudss N A.mtx           # 0 = ordinary single GPU, N>0 = MG
HELP
}
function coop_platform(){
 [[ "$1" =~ ^[1-8]$ ]] || { echo 'require N = 1..8' >&2;exit 2; }
 export PEERS=$1
 [[ -r "$2" ]] || { echo "matrix not readable: $2" >&2;exit 2; }
 export SYMBOLIC_BUDGET=${SYMBOLIC_BUDGET:-$(awk '!/^%/ && NF==3 {print ($1>=1000000?275000000:155000000);exit}' "$2")}
}
function coop_deps(){
 export CKTSO_DIR="$root" DEPS="$root/archives" NGSPICE_DIR="$root/ngspice-47"
 sha256sum -c x2src.sha256 >/dev/null
 bash dependencies.sh
}
case "${1:-help}" in
 check) cd "$root";sha256sum -c MANIFEST.sha256;;
 extract) cd "$root";python3 x2_inputs.py;;
 build)
    cd "$root"
    mode=${2:-lu}
    [[ $mode =~ ^(lu|operators|spice|all)$ ]] || { coop_usage;exit 2; }
    sha256sum -c MANIFEST.sha256 >/dev/null
    coop_deps
    if [[ $mode == lu || $mode == all ]];then
        mkdir -p x2bin
        g++ -O3 -std=c++17 -ffp-contract=off verify_solution.cpp -o x2bin/verify
        python3 x2_inputs.py
        bash multi/robust.sh branch4
        bash multi/build.sh pool0 pool
    fi
    if [[ $mode == operators || $mode == all ]];then
        bash operators/library.sh kernels0
        bash operators/build.sh kernels0
    fi
    if [[ $mode == spice || $mode == all ]];then
        bash live/build_clean.sh online47
    fi
    echo "Built $mode";;
 bench)
    [[ $# == 3 || $# == 4 ]] || { coop_usage;exit 2; }
    coop_platform "$2" "$3"
    exec "$root/branch4/test" "$3" 10 auto 0 8 11 "${4:-static}";;
 solve)
    [[ $# == 5 ]] || { coop_usage;exit 2; }
    coop_platform "$2" "$3"
    exec "$root/branch4/solve" "$3" "$4" "$5";;
 verify)
    [[ $# == 4 ]] || { coop_usage;exit 2; }
    exec "$root/x2bin/verify" "$2" "$3" "$4";;
 pool)
    [[ $# -ge 3 && $# -le 5 ]] || { coop_usage;exit 2; }
    coop_platform "$2" "$3"
    export JOBS=${4:-96}
    [[ "${5:-static}" =~ ^(static|dynamic)$ ]] || { coop_usage;exit 2; }
    if [[ "${5:-static}" == dynamic ]];then export DYNAMIC=1;else export DYNAMIC=0;fi
    export NO_BIND=1
    exec "$root/pool0/test" "$3" 10 auto 0 8 7 perturb;;
 kernels)
    [[ $# == 2 ]] || { coop_usage;exit 2; }
    coop_platform 1 "$2"
    tmp=$(mktemp -d)
    for b in 0 1 2 3 4;do
       echo "operator $b"
       if [[ $b -eq 0 ]];then export REPLAY=1;else unset REPLAY;fi
       OPS=$b DUMP_PERM=$tmp/$b.pq DUMP_PLAN=$tmp/$b.nodes "$root/kernels0/test" "$2" 10 auto 0 8 11 static
       cmp "$tmp/0.pq" "$tmp/$b.pq";cmp "$tmp/0.nodes" "$tmp/$b.nodes"
       sha256sum "$tmp/$b.pq" "$tmp/$b.nodes"
       if [[ $b != 0 ]];then unlink "$tmp/$b.pq";unlink "$tmp/$b.nodes";fi
    done
    unlink "$tmp/0.pq";unlink "$tmp/0.nodes";rmdir "$tmp"
    echo FINISHED;;
 spice)
    [[ $# -ge 2 ]] || { coop_usage;exit 2; }
    out=$(realpath -m "$2");shift 2;cd "$root"
    sha256sum -c online47/ready.sha256 >/dev/null
    export OMP_NUM_THREADS=1 FRONT_THREADS=1 PYTHONUNBUFFERED=1
    exec python3 live/launch.py "$out" "$@";;
 build-cu)
    [[ $# == 2 ]] || { coop_usage;exit 2; }
    lib=$(realpath "$2");cd "$root"
    mkdir -p mg0
    python3 multi/cudss.py mg0
    g++ -std=c++17 -O3 -ffp-contract=off -I. -I"$lib/include" -I"$CUDA_HOME/include" mg0/mg.cpp -L"$lib/lib" -L"$CUDA_HOME/lib64" -l:libcudss.so.1 -lcudart -Wl,-rpath,"$lib/lib:$CUDA_HOME/lib64" -o mg0/mg
    ldd mg0/mg >mg0/libs
    if grep -q 'not found' mg0/libs;then cat mg0/libs;exit 3;fi;;
 cudss)
    [[ $# == 3 && $2 =~ ^[0-8]$ ]] || { coop_usage;exit 2; }
    export MG_COUNT=$2 CUDSS_DETAILS=1 SEQUENCE=static
    exec "$root/mg0/mg" "$3" keep default;;
 help|--help|-h) coop_usage;;
 *) coop_usage;exit 2;;
esac
