# 60 个稀疏矩阵与 80 条 NGSPICE 实例轨迹

数据来自 [SuiteSparse Matrix Collection](https://sparse.tamu.edu/)。原始矩阵按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 提供，详见[集合的引用与许可说明](https://sparse.tamu.edu/about)。本包逐字保留各 Matrix Market 归档、元数据、作者信息及相关引用。每个下载地址、原包与主矩阵 SHA-256 见 [inventory.csv](inventory.csv)。[cohorts.txt](cohorts.txt) 记录原始、开发和按来源分开的留出集。

- Timothy A. Davis 和 Yifan Hu，2011，[The University of Florida Sparse Matrix Collection](https://doi.org/10.1145/2049662.2049663)，ACM TOMS 38(1)。
- Scott P. Kolodziej 等，2019，[The SuiteSparse Matrix Collection Website Interface](https://doi.org/10.21105/joss.01244)，JOSS 4(35)。

其中 [twotone](https://sparse.tamu.edu/ATandT/twotone) 与 [pre2](https://sparse.tamu.edu/ATandT/pre2) 是 AT&T 的频域谐波平衡问题。它们不提供原始右端项。第一批 40 个矩阵中 18 个有原始右端项，共 36 列。第二批 20 个矩阵的逐项下载地址、作者组、原始压缩包和主矩阵哈希见 [external/inventory.csv](external/inventory.csv)，其中 13 个有原始右端项，共 197 列。这一批覆盖电路、电网、最优潮流等问题。两个批次中的 Bomhof circuit_1 至 circuit_4 还随附原始解。读入对称矩阵时展开上下三角，保留显式零。基准中的数值扰动、对角缩放与构造右端项在内存单独生成，未改原始档案。

实际瞬态数据取自本工作区的 NGSPICE 47 多实例捕获。包括 adder 32 个实例、ro17 32 个实例和 c432 16 个实例。完整包中 [trajectories/index.csv](trajectories/index.csv) 记录原捕获、逐步索引、压缩与展开数据的 SHA-256。[trajectories/pack.py](trajectories/pack.py) 从已有采集文件重新打包。回放只需要附带的 frames.gz，不需要另行运行捕获。

每个 frames.gz 按小端存储，依次为 5 个 int32 头字段（标志 0x53504931、矩阵阶数 n、存储数 m、实例数、帧数），各实例结束帧的累积计数，CSC 列指针 n+1 个 int32，行号 m 个 int32，以及顺序排列的各帧。每帧为 m 个 FP64 数值、n 个 FP64 右端和 n 个 FP64 参考解。模拟器的其它内部状态没有打包。

离线包另含用户提供的 ngspice-47.tar.gz 和 [METIS 5.1.0 原始源码包](https://karypis.github.io/glaros/files/sw/metis/metis-5.1.0.tar.gz)，各自许可和署名保存在源码包中。仅编译 NGSPICE 随附的 AMD、用于 CPU 独立复核的 KLU 和 METIS。具体构建命令见求解器包。未附 CKTSO、cuDSS 或任何许可证密钥。

完整包已含上述数据。精简包仅含程序、索引、分析、日志和结果。若之前下载了 40 矩阵数据包，可只合并其中的 archives 目录。完整包解压后在 task1-v810 运行以下命令。完整性清单覆盖所有文件，offline.sha256 单独覆盖第一批 40 个矩阵与两个公开依赖。

```bash
python3 rebuild.py --check
bash run.sh extract
```
