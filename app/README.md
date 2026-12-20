# spicex · 独立求解与电路仿真

同一个命令接受 Matrix Market 矩阵、单个 SPICE 网表、多个网表或网表内的数值扫描表。Linux x86-64，Python 3.11 以上。在仓库根目录执行一次本地构建，程序放到 `work/`，不需要 sudo。只运行可信的网表和模型。保留输入原有的相对目录结构。

## 准备

快速试用可在干净的 Linux 检出中安装发行版的 ngspice 和 SuiteSparse 开发包，运行 `make cpu-system` 与 `make test-cpu`。详见[测试说明](../docs/TESTING.md)。以下介绍复现实验使用的源码构建。

安装 GCC/G++、make、flex、bison、GNU coreutils、taskset。H200 后端使用 CUDA 13 的 nvcc，建议 GCC 13。把 [NGSPICE 47](https://ngspice.sourceforge.io/download.html) 的发布包放到 `archives/ngspice-47.tar.gz`。SHA-256 应为 `894e649651f1838a14095e5a5439e7d3aa63e87ede14d283173fda4fcdef675f`。不解压。

| 可选本地文件 | 启用能力 |
|---|---|
| `archives/metis-5.1.0.tar.gz` | H200 独立 X2 求解器。SHA-256 为 `76faebe03f6c963127dbb73c13eab58c9a3faeae48779f049066a21c087c5db2` |
| `archives/H200-SPICE-Task2-Run.zip` | Public100 专用批量引擎。使用此前授权的离线包，需 16 个连续物理核、Sapphire Rapids 兼容 AVX-512 和 OpenSSL 3 开发库。常规 Datasweep 可独立使用 |

```bash
python3 spicex install
python3 spicex A.mtx --rhs b.mtx -o x.mtx
python3 spicex demo.cir -o single
python3 spicex public100.sp -o public
python3 spicex a.net b.net c.net -o mixed --fast --explain
```

在纯 CPU 机器可用 `python3 spicex install --cpu-only`。每次使用新的输出路径。支持 `--mode solve` 和 `--mode spice`，默认按 Matrix Market 文件头识别。`--explain` 给出后端、失败重试和计时。尊重进程可见核与 CUDA 设备。`--fast` 是允许仿真改变数值轨迹的选项，无需手动选择硬件。

## 适用边界

- 矩阵支持实数稀疏方阵的 Matrix Market 坐标格式，通用或对称，行数小于 200 万、存储项少于 1,200 万。右端可为单列纯文本、Matrix Market 数组或坐标文件，最多 256 列、共 6,400 万元素。不自动补造右端。结果为列主序 Matrix Market 数组。
- 先由 KLU 分析块三角结构和填充，按估算浮点量、因子大小、对角缺失、右端列数与冷启动代价决定是否调用 X2。估计式只用于分流。X2 拒绝或校验失败时重新走 CPU。独立验证器用长双精度按输入顺序累加，要求每列范数后向误差不超过 `1e-10`，失败不发布。它不保证病态系统的前向误差。
- 网表面向单次 `.tran`、`.op`、`.ac` 或 `.dc`。相对 `.include` 和 `.lib` 路径从输入文件所在目录解析。交互式 `.control`、执行外部命令、多分析组合和完整 HSPICE 方言未支持。扫描支持一张 `.data` 数值表、`.tran ... sweep data=名称` 和每行一个被扫参数的 `.param` 声明。输出按输入次序编号，`test_001.raw` 等为双精度二进制 RAW，扫描另写 `test_001_tran.out`。保留各自的错误检查和终止时间核验。
- 默认由原版 NGSPICE 47 执行。对扫描和已验证的 PTM 网表启用 KLU。`--fast` 下，满足结构、模型哈希、表维度和资源条件的 100 行扫描可调用 V10 共享初始化和 `pathchecked1t2` 步长预测。满足 PTM 模型号、静态参数、计算开关和规模要求时，V11 以本次命令共享的一张 H200 处理就绪器件，CPU 处理其余部分。网表求解过程中不逐轮导出矩阵。启动失败或不满足条件时使用常规仿真。真实测试范围为附带的 ISCAS-85 电路和 Public100，陌生拓扑请先与默认路径对照。
- 当前统一的是输入、调度和验收入口。独立矩阵可用 X2。NGSPICE 的线性求解留在原引擎内。历史多卡 LU 实验在 [任务一协同版](../task1/Coop/README.md)，当前统一入口不会自动拆分单矩阵到多卡。V11 进程在一批任务完成后退出。

## 验收

使用原实验归档的 task1 和 task2 目录。`mixed` 另需按 [V11 复现说明](../v11/README.md) 建立原版 `ref`。下列脚本皆从命令外计时，独立验收在计时后执行。`app/real.py` 读取 TSOPF 的五个原始归档，核对全部 RHS，使用匿名文件名。

```bash
python3 -B app/accept.py work/check1 /path/to/task1 /path/to/task2 matrix
python3 -B app/accept.py work/check2 /path/to/task1 /path/to/task2 sweep
python3 -B app/grids.py work/check2 /path/to/task2
python3 -B app/accept.py work/check3 /path/to/task1 /path/to/task2 mixed
python3 -B app/real.py /path/to/tsopf-archives work/check4
```

[验收结果](RESULTS.md) · [V11 实验](../v11/RESULTS.md)
