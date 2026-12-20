# H200 节点 CPU 重分解与求解对照

## 实验设计

g0010、g0011 各有两颗 Intel Xeon Platinum 8558，每颗 48 个物理核，均为每核一个硬件线程。使用这两台主机上一轮 cuDSS 的十张 Matrix Market 矩阵。逐个检查解压文件 SHA-256，保留显式零，按对称存储扩展 G2_circuit，然后按一般实矩阵做 FP64 LU，单个右端项。cpu.cpp 复用 GPU 测试的输入、参考解和残差代码。从确定性解生成 b=Ax，每轮重复相同系数。原赛题的两张电网矩阵和实际 RHS 缺失。该回放不含网表仿真和 Newton 迭代间数值变化。

每个后端与线程设置在每个节点启动三个独立进程。每进程先做分析、首次分解及求解，再预热两轮，随后单独计时七轮。每轮使用 CLOCK_MONOTONIC 测重分解和一轮求解的联合墙钟，不计数据读取、CSR 或 CSC 转换、符号分析、首次分解和验证。每进程一共验算十次，相对 L2 误差上限为 1e-6，归一化无穷范数残差上限为 1e-10。只有三次进程均通过的配置才取 21 次的中位数。主表为两个节点中位数的算术平均，时间单位 ms。未通过项在 incomplete.csv 记录。线程数是请求的线程预算，库可以使用更少的线程。

- klu1 使用 ngspice 47 内置 KLU，列格式，klu_refactor 与 klu_solve，含覆写前 RHS 复制。
- ckt 使用 CKTSO 的 CKTSO_Refactorize 与 CKTSO_Solve。fused 使用 CKTSO_RefactorizeAndSolve。CKTSO 以 CSR 格式求原系统。首次分解带主元选择。
- pardiso 使用 Intel oneMKL 2025.3.0，LP64、GNU 线程层，mtype=11。一次阶段 11 后连续阶段 22 和 33。
- mumps1 使用 Ubuntu 的顺序 MUMPS 5.6.2 与单线程 OpenBLAS。一次 job 1 后连续 job 2 和 3，含覆写前 RHS 复制。MUMPS 与 PARDISO 都复用分析，数值分解内部工作可与固定主元快速重分解不同。
- cuDSS08 是上轮 cuDSS 0.8.0.10 最大对角乘积匹配、默认排序的显存内重分解加求解，cuDSS08_IO 同时计入系数和右端项上传及结果回传，cuDSS10 为 1.0.0.35 默认配置。原始 GPU 统计在 gpu.csv，本次未重跑 GPU。

## 读表

comparison.csv 中每个后端名称后的数字表示线程预算。cpu_ms 为同一矩阵跨两机平均后测试范围内最短的 CPU 配置，fastest_tested 为该配置。cpu_over_gpu 为这个时间除以同矩阵 cuDSS08，超过 1 代表 H200 快。逐行选优是事后对照，不能解读成已实现的自动选择器。by_node.csv 提供分节点结果，latency.csv 和 processes.csv 提供通过项的逐轮和逐进程数据。汇总几何平均给每张矩阵相同权重，时间总和对应各算一次。没有用参赛队的冷启动加权值计算加速比。

concurrency.csv 使用八个 CKTSO 单线程进程，各有独立矩阵副本、求解器和工作区。加载、初始化与预热后，用同步派发的一轮试跑选批长。正式测五批，每批计最早开始到最晚结束，包含进程启动计算的时间差。每批结束验算各进程的最后一次解。该测试对相同矩阵反复求解，amortized_ms 是总时间除以全部完成数，systems_s 为总吞吐量。不能把它当作单次延迟。没有跑 GPU 多实例吞吐对照。

## 绑核与原始记录

- lat 目录是单线程和八线程实验。为控制过长的单线程作业耗时，各组绑在不同的核心上并行运行。CKTSO 用 16 或 16–23，PARDISO 用 24–31 或 32–34 中各一个核，KLU 用 35–37 中各一个核，MUMPS 用 38–40 中各一个核。并行组可能共享内存带宽、末级缓存及功耗预算。
- clean 目录中，16 和 32 线程实验顺序执行，使用第二颗处理器的 64–79 和 64–95 核。parallel 目录中八进程实验使用 64–71。socket 目录中全单路 48 核复测等其他队列结束后在 0–47 核单独执行。没有尝试双路 96 核极限调优。
- 早期辅助试验的核心范围内发现第 60 核有持续负载。两台机器统一排除早期 out 和 tp 目录，包含初版短超时队列和冒烟测试。原始压缩包保留这些日志供核查。统计只读 lat、clean、socket 和 parallel。

## 复算和复跑

在本目录用 Python 3 执行 `python3 summarize.py` 可直接从日志复算。重新跑 CPU 需要 Linux x86-64、g++、gcc、GNU coreutils 等。按实际拓扑修改脚本绑核位置。每节点使用独立空目录。第三方软件及授权文件请按其许可自行准备，本包不含授权文件。

1. 使用上一轮 task1 包里的 inputs.tar，另备 NGSPICE 官方归档 ngspice-47.tar.gz 和 CKTSO 官方仓库提交 98f4077568a56174737016e771aef624d6efe9dc 的源码归档 cktso-lock.zip。执行 `python3 package_inputs.py`，解包十张矩阵并生成本地 common.tgz。
2. 使用 PyPI 的 mkl 2025.3.0 Linux x86-64 wheel 命名为 mkl.whl。Ubuntu 24.04 用 apt-get download 下载 libmumps-seq-5.6t64、libmumps-headers-dev、libscotch-7.0、libopenblas0-pthread 至 debs 目录，用 `tar czf libs.tgz debs` 打包。相应哈希可在 environment.txt 和 prepare.sh 核查。
3. 执行下面的命令。运行结束后每台节点单独归档，按主机名保存为 g0010.tgz 或 g0011.tgz，复制回汇总目录。

```bash
bash prepare.sh "$PWD/mtx"
bash build.sh
bash latency.sh > separate.log 2>&1 &
p=$!
( bash wide.sh && bash more.sh ) > wide.log 2>&1 &
q=$!
wait "$p"
wait "$q"
bash socket.sh > socket.log 2>&1
tar czf "$(hostname -s).tgz" lat clean parallel socket separate.log wide.log socket.log environment.txt link.txt
```
