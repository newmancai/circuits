#include <cutlass/cutlass.h>
#include <cutlass/gemm/device/gemm.h>
#include <cutlass/gemm/device/gemm_array.h>
#include <cutlass/arch/mma_sm90.h>
using namespace cutlass;
using R=layout::RowMajor;
using C=layout::ColumnMajor;
template<int M,int N,int K> using Shape=gemm::GemmShape<M,N,K>;
using E=epilogue::thread::LinearCombination<double,1,double,double>;
template<int TB,int W> int product(int m,int n,const double* a,const double* b,double *p,cudaStream_t stream){
    using G=gemm::device::Gemm<double,R,double,C,double,R,double,arch::OpClassTensorOp,arch::Sm90,
                   Shape<TB,TB,16>,Shape<W,W,16>,Shape<16,8,4>,E,gemm::threadblock::GemmIdentityThreadblockSwizzle<>,3,1,1>;
    typename G::Arguments args({m,n,16},{a,16},{b,16},{p,n},{p,n},{1.,0.});
    G op;
    Status s=op.can_implement(args);
    if(s!=Status::kSuccess)return int(s);
    return int(op(args,nullptr,stream));
}
template<int TB> int tiles(int cnt,double const *const *a,double const *const *b,double **p,cudaStream_t stream){
    using G=gemm::device::GemmArray<double,R,double,C,double,R,double,arch::OpClassTensorOp,arch::Sm90,
                   Shape<TB,32,16>,Shape<16,16,16>,Shape<16,8,4>,E,gemm::threadblock::GemmBatchedIdentityThreadblockSwizzle,3,1,1>;
    typename G::Arguments args({16,16,16},a,R(16),b,C(16),p,R(16),p,R(16),{1.,0.},cnt);
    G op;
    Status s=op.can_implement(args);
    if(s!=Status::kSuccess)return int(s);
    return int(op(args,nullptr,stream));
}
extern "C" int cut_one(int mode,int m,int n,const double* a,const double* b,double *p,cudaStream_t stream){
    if(mode==64)return product<64,32>(m,n,a,b,p,stream);
    return product<32,16>(m,n,a,b,p,stream);
}
extern "C" int cut_list(int mode,int cnt,const double *const *a,const double *const *b,double **p,cudaStream_t stream){
    if(mode==32)return tiles<32>(cnt,a,b,p,stream);
    return tiles<16>(cnt,a,b,p,stream);
}
