#pragma once
#include "core.cuh"
#include <algorithm>
#include <cstdlib>
#include <cstring>
#include <cstdio>
#include <iostream>
#include <stdexcept>
#include <vector>
#include <string>
#include <numeric>
#include <fstream>
#include <filesystem>
#include <cassert>
#include <chrono>
#include <array>
#define CU(x) do{auto e_=(x); if(e_!=cudaSuccess){fprintf(stderr,"%s:%d: %s %s\n",__FILE__,__LINE__,#x,cudaGetErrorString(e_)); std::exit(101);}}while(0)
using std::vector;
using std::string;
template<class T> static T *allocate(size_t n){
    T *p;CU(cudaMalloc(&p,n*sizeof(T)));return p;
}
template<class T> static T *upload(const vector<T> &v){
    auto p=allocate<T>(v.size());CU(cudaMemcpy(p,v.data(),v.size()*sizeof(T),cudaMemcpyHostToDevice));return p;
}
template<class T> static vector<T> readback(const T *p,size_t n){
    vector<T> v(n);CU(cudaMemcpy(v.data(),p,n*sizeof(T),cudaMemcpyDeviceToHost));return v;
}
template<bool DEBUG,bool PROFILE> __global__ __launch_bounds__(NX_THREADS)
void nx_replay(const NsLayout *l,const int *ids,NsState *state,NxWork *work,NsCheck *proof,const int *off){
    const int idx=blockIdx.x;
    nx_run<DEBUG,PROFILE>(l+ids[idx],state+idx,work+idx,DEBUG?proof+off[idx]:nullptr);
}
