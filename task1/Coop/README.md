# H200 协同稀疏 LU 和 NGSPICE 47

这个目录支持在同一台 Linux 节点上使用 1 到 8 张 NVIDIA H200。程序按 CUDA_VISIBLE_DEVICES 的顺序使用前 N 张卡，单矩阵模式需要首卡和每张工作卡可双向直接访问。构建机器要有可用的 CUDA 13 工具链、GNU C/C++、OpenMP、Python 3.10 或更高版本、Bash、GNU 核心工具和 make。NGSPICE 的配置和编译还需要常规开发工具，例如 flex 和 bison。所有源码与随附输入可离线使用。请在干净目录运行，GPU 试验前确认所选设备空闲。

## 单矩阵重分解与求解

```bash
export CUDA_VISIBLE_DEVICES=0,1,2,3
bash coop.sh check
bash coop.sh build
for n in 1 2 4; do bash coop.sh bench "$n" examples/G2_circuit.mtx; done
bash coop.sh bench 4 examples/G3_circuit.mtx
bash coop.sh bench 4 examples/ASIC_100k.mtx perturb
bash coop.sh solve 4 examples/TSOPF_FS_b39_c30.mtx examples/TSOPF_FS_b39_c30_b.mtx out.mtx
bash coop.sh verify examples/TSOPF_FS_b39_c30.mtx examples/TSOPF_FS_b39_c30_b.mtx out.mtx
```

`bench` 使用存档原矩阵和可检验的构造解，默认每次重做数值分解和求解，耗时单位为 ms。首解 first 包含首次分析、排序、图构建和可能的主元失败重试，计时从输入装载完毕后开始。热时间 io 包含输入输出传输、GPU 残差保护和必要的迭代精化。resident 排除系数、右端和解向量的主机往返。热时间为预热后 11 次的中位数，计分代理值 proxy = io + 0.005 × first。CPU 对每个答案复算误差，校验耗时另计。`perturb` 改变非零系数和右端，`scaled` 使用二的幂进行缩放。

`solve` 读取用户给出的真实 A 和 B，按列执行完整重分解与求解，最后创建 X。输出文件必须尚不存在。A 为无重复条目的 Matrix Market 实数方阵，坐标格式，下三角对称存储或一般存储。当前实现限定阶数小于 200 万，输入条目少于 1200 万。B 支持一般实数数组或坐标格式，见 x2src/vector.h。外部校验使用长双精度累积。残差小不保证病态系统的前向误差小。请检查 warning、收敛状态和输出。主元与工作空间限制仍可能使算例被拒绝。

多卡按真实 L、U 的连接关系拆分可独立消元的部分，每张卡保留完整符号计划和设备工作区。程序将局部 Schur 增量汇到首卡完成分隔部分，再分发回代所需分量。观察 partition、branch worker、traffic、branch_probe 和 quality。若有空闲分区、重试或整次单卡回退，应单独披露。多卡会增加初始化开销。短任务宜从单卡起步。可用 `FIRST_LEVEL=10 CUT_LEVEL=47 DELTA=1 bash coop.sh bench 2 examples/twotone.mtx` 复现实验性的中段切分。该参数只适合这个特定计划。

## 多个独立请求

```bash
bash coop.sh pool 4 examples/ASIC_100k.mtx 96 static
bash coop.sh pool 4 examples/ASIC_100k.mtx 96 dynamic
```

独立请求使用同一结构，预先生成扰动系数和右端，重复 7 批。wall 为一批的墙钟，ips 为每秒完成的系统数。每个求解均执行设备残差检查，末批全部结果另作主机校验。启动、分析和请求准备在批计时外，不能把吞吐倍数用于单矩阵延迟。根据可用锁页主机内存调整请求数。

## 算子与 cuDSS 对照

```bash
bash coop.sh build operators
bash coop.sh kernels examples/ASIC_100k.mtx
bash coop.sh kernels examples/G2_circuit.mtx
```

纯乘法和带索引更新的回放来自实际因子和求解数据。回放仅覆盖块宽大于 1 的稠密更新，保留补齐和右端列。五种实现均再接入完整求解。0 为融合实现，1 为 cuBLAS，2、3 为 CUTLASS 两种配置，4 为拆开的自研乘法和回写。融合版无单独纯乘法时间。运行脚本逐字节比较重排与节点计划。CUTLASS 4.9.0 的头文件和许可证在 operators/cutlass-headers.tgz 中。

可选比较器另需用户提供 cuDSS 1.0 的 include 和 lib 目录，不随包提供。执行 `bash coop.sh build-cu /path/to/nvidia/cu13`，再运行 `bash coop.sh cudss 0 examples/G2_circuit.mtx` 和 `bash coop.sh cudss 4 examples/G2_circuit.mtx`。内置求解器不依赖 cuDSS、CKTSO、GLU、cuBLAS 或 CUTLASS。AMD 排序来自 NGSPICE 的 KLU 子目录，嵌套剖分使用 METIS，源码及原许可保留在 archives 中。

## NGSPICE 端到端

```bash
bash coop.sh build spice
bash coop.sh spice runs-01 --decks 4 --budget 8 --gpus 1,2,4
bash coop.sh spice runs-02 --decks 16 --budget 8 --gpus 1,2,4 --serial --reps 3
```

每次使用新输出目录。脚本从当前进程允许的物理或逻辑 CPU 集合中取连续的预算个编号，建议用 taskset 先选定同一 NUMA 节点的物理核心。串行选项额外测原版 CPU 单进程顺序执行。默认测试原版 CPU 多进程与每实例一个仿真进程、每卡多个请求槽的 GPU 服务。预算包括调度线程。输出目录含 summary.csv、输入网表、日志、二进制波形和逐实例校验结果。脚本不提前读取首个矩阵或 CPU 答案作为求解输入。一个批次只支持同一拓扑的一组实例。

默认 c432-switch 来自 NGSPICE 47 的 c432 示例，采用 3.2 ns 瞬态、错相脉冲和温度、电压变化，观察一个保存的电压。可选 --scene ro17、adder、c432、c432-wide。CPU 负责网表、工作点、器件装配、时间步和收敛判断，GPU 接收真实 Newton 迭代的数值矩阵与右端。若重排、gmin 或校验需要，保留 CPU KLU 路径。total_ms 从仿真进程及 GPU 服务启动前到全部退出，包含传输与调度，排除测试集生成和事后比对。CPU 与 GPU 波形同时在两条原始网格和 2049 点共同网格比较，要求相关系数大于 0.9、平均绝对误差小于 1 mV，并核对终止时间。研究原型限于 Linux、NVIDIA CUDA、实数系统及指定网表，不代表其他平台或赛题隐藏输入。

demo2.csv 提供随包矩阵的 SuiteSparse 原地址和哈希。live/decks.tgz 保留示例网表，生成方式见 live/experiment.py 和 live/load.py。请遵守上游源码和数据各自的许可。
