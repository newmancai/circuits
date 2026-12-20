set -euo pipefail
export CKTSO_DIR=${CKTSO_DIR:-$PWD}
export MTX_DIR=${MTX_DIR:-$PWD/mtx}
export CUDA_HOME=${CUDA_HOME:-/usr/local/cuda}
export PATH="$CUDA_HOME/bin:$PATH"
export OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=1
export LD_LIBRARY_PATH="$PWD:$CKTSO_DIR:$CUDA_HOME/lib64:${LD_LIBRARY_PATH:-}"
export TMPDIR=$PWD/tmp
mkdir -p "$TMPDIR"
if [[ -f "$CKTSO_DIR/cktso.lic" && ! -e cktso.lic && ! -L cktso.lic ]];then ln -s "$CKTSO_DIR/cktso.lic" cktso.lic;fi
