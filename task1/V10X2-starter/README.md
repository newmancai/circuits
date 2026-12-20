# V10-X2 独立 GPU 版

这是任务一的八矩阵复现包。数值分解、求解、图重放和误差检查使用包内 CUDA/C++ 源码，默认构建不链接 GLU、cuDSS 或 CKTSO。符号阶段使用随包提供的 AMD 与 METIS。需要 Linux x86-64、H200、nvcc、GCC 和 G++、OpenMP、Bash、Python 3.9 以上与 GNU 工具。实测 CUDA 13.2 和 GCC 13.3。无需联网或 sudo。

## 先跑 twotone

解压后进入 `task1-x2`。脚本使用进程可见的第一张卡。若作业系统已设置 CUDA_VISIBLE_DEVICES，保留其设置。在裸机上先确认空闲的物理卡，在运行前设好这个环境变量。

```bash
bash x2.sh demo
```

这一步检查所有文件、解出 8 张矩阵、编译两个程序，再跑 twotone。二次执行只需 bench。

```bash
bash x2.sh bench examples/twotone.mtx
bash x2.sh bench examples/twotone.mtx perturb
bash x2.sh bench examples/ASIC_100k.mtx
bash x2.sh bench examples/ASIC_680ks.mtx
bash x2.sh bench examples/G2_circuit.mtx
bash x2.sh bench examples/TSOPF_FS_b9_c6.mtx
bash x2.sh bench examples/TSOPF_FS_b162_c1.mtx
bash x2.sh bench examples/Hamrle3.mtx
bash x2.sh solve examples/TSOPF_FS_b9_c6.mtx examples/TSOPF_FS_b9_c6_b.mtx voltage.mtx
bash x2.sh solve examples/add32.mtx examples/add32_b.mtx add32_x.mtx
bash x2.sh solve examples/Hamrle3.mtx examples/Hamrle3_b.mtx solution.mtx
bash x2.sh verify examples/Hamrle3.mtx examples/Hamrle3_b.mtx solution.mtx
```

`bench` 末行有 PASS 才算有效。所有时间单位为毫秒。`io` 包含上传 A 的值和 b、重分解、求解、检查、下载 x 和同步。`resident` 是显存驻留路径。`first` 含首次求解和初始化，不含读盘或外部验算。`proxy` 为 io + 0.005 × first，适用于和同公式的文档数值比较。热态为 2 次预热后 7 次的中位数。外部验算要求归一化残差 ≤ 10⁻¹⁰、二范数相对解误差 ≤ 10⁻⁶。`quality` 显示设备端分量残差触发的修正次数和超出目标次数。两次修正后若仍超出内部分量目标，会记录 above_target。外部验算独立计分。

`bench` 通过 A 乘一个确定的参考向量构造 b。twotone 原始归档没有 b。`solve` 从文件读取用户的 b，支持矩阵维度匹配的稠密或坐标式实数 Matrix Market 文件，坐标式整数 b 也可读取。包里的 add32、TSOPF_FS_b9_c6、TSOPF_FS_b162_c1 和 Hamrle3 均附原始 b。输出文件必须不存在。多列 b 会逐列重新分解，最多 256 列、6400 万个数。给定 A 需为方阵，Matrix Market coordinate real general 或对称下三角，1 基下标，无重复坐标，阶数小于 200 万，存储项少于 1200 万。程序支持的符号填充、内存和数值条件有限。求解失败会返回非零退出码。无参考解时可验证残差，无法保证病态系统的前向误差。

第二次运行 solve 需指定新文件名。独立的 CPU 程序 verify_solution.cpp 用 long double 按文件顺序累加，直接读取写出的解。它报告每列的无穷范数归一化残差、分量残差与绝对残差，以归一化残差为验收门槛。极端病态输入还需检查分量残差。可另传单列参考解二进制文件，格式是小端 int32 的 n 和 1，接着为 FP64 的 b 和 x 各 n 个数，校验 b 一致后同时检查二范数相对解误差。该文件不会交给 solve。

## 看代码

- `x2src/v.cu` 是基准入口，`x2src/solve.cu` 是处理原始输入的应用入口。两者共用内核。
- `assignment.h`、`order.h`、`reduce.h` 与 `cost.h` 做数值匹配、强连通分量和有向消元。`quotient.h` 按收缩图度数的中位数选阈值，处理缺对角元且存在高连接度枢纽的对称输入。
- assignment.h 还实现了紧边分阶段增广和带回退的拍卖预处理。network.h 识别部分含大量等式约束的稀疏网络，先排局部可消元块，再排边界，数值重分解仍使用完整 A。
- `pivot.h` 检查数值前缀。`choice.h` 和 `prediction.h` 评估候选排序的填充、工作量和依赖深度。
- `planner.h` 与 `engine.cuh` 构建执行计划及 CUDA Graph。`tiles.cuh` 把多面板读取索引预排成连续访问，`band.cuh` 合并尾段回代。`single.cuh`、`panel_v10.cuh` 和 `kernels.cuh` 含 FP64 面板和 MMA 更新。`refine.cuh` 与 `fix.cuh` 负责残差与修正。
- 若已单独获得 CKTSO CPU 的授权库，可以设置 `X_BACKEND=cktso` 和绝对路径 `CKTSO_DIR`，配置好本机授权后重新 build 和 bench。两者都要保持相同环境。默认独立版无需这些条件。结果中 `backend standalone=1` 表示独立版。

## 来源与限制

X2 的排序规则经过扩展集反馈调整。示例只检验可复现性，不能据此推断未见矩阵的性能。矩阵来自 [SuiteSparse Matrix Collection](https://sparse.tamu.edu/)，保留原始归档、作者和元数据，按[集合的署名许可说明](https://sparse.tamu.edu/about)使用。[数据清单](demo2.csv)列出下载地址和文件哈希。引用 Davis 与 Hu 的[矩阵集合论文](https://doi.org/10.1145/2049662.2049663)以及 Kolodziej 等的[集合网站论文](https://doi.org/10.21105/joss.01244)。AMD 来自 NGSPICE 47 的 KLU 源码。另附 [METIS 5.1.0](https://karypis.github.io/glaros/files/sw/metis/metis-5.1.0.tar.gz)。许可和署名在各自的源码归档内。测试使用真实稀疏矩阵，结果不能直接代表完整 SPICE 仿真的耗时。
