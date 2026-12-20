# Circuits

[![CI](https://github.com/newmancai/circuits/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/newmancai/circuits/actions/workflows/ci.yml)
[结果与复现](docs/RESULTS.md) · [测试与 CI](docs/TESTING.md) · [使用手册](app/README.md) · [更新记录](CHANGELOG.md)

`spicex` 通过同一入口处理两类问题。输入稀疏矩阵与一个或多个右端，输出线性方程组的解。输入一个或多个网表，输出 NGSPICE 波形，支持从 Datasweep 一次展开多组参数。

| 想做什么 | 从哪里开始 |
|---|---|
| 先确认环境能用 | 下面的 CPU 示例只需要 Linux 发行版软件包 |
| 比较单卡和多卡 LU、cuDSS 与 CPU | [任务一实验索引](task1/README.md) · [X2 求解器](task1/V10X2-starter/README.md) · [多卡和算子](task1/Coop/README.md) |
| 复现跨电路调度和器件合批 | [任务二 V11](v11/README.md) · [六电路快速复现](docs/RESULTS.md#v11) |
| 检查同一电路扫描 100 组参数的结果 | [任务二 Public100](v10/nextsp/REPORT.md) · [统一入口验收](app/RESULTS.md) |

## 快速上手

在全新检出的仓库根目录执行。以下为 Ubuntu 24.04 的 CPU 例子，使用随仓库提供的小样例。每次运行请给一个尚不存在的输出路径。

```bash
sudo apt-get update
sudo apt-get install -y git make python3 g++ ngspice libsuitesparse-dev
make check
make cpu-system
make test-cpu

./spicex examples/system.mtx --rhs examples/rhs.mtx -o work/x.mtx --explain
./spicex examples/rc.cir examples/sweep.sp -o work/waves --explain
```

矩阵解的两列依次为 `[1, 2]` 和 `[-1, 0]`。仿真应得到 4 个 RAW 波形和 3 个扫描文本文件。测试用 RC 充电解析解逐点校验电压。

H200 与 NGSPICE 47 源码构建请在另一份干净检出中按[安装说明](app/README.md)执行。`--explain` 显示选择与回退。默认保留网表的收敛和步长设置。独立矩阵可调用 X2，电路牛顿迭代中的线性求解仍由 NGSPICE 完成。历史多卡 LU 实验有独立入口。

## 实测摘要

以下为两台 H200 节点各自运行的归档结果。`make reports-check` 从 CSV 复算并校验本节。[复现指南](docs/RESULTS.md)列出了输入、轮数、计时范围、原始表列名和精度条件。

<!-- results:start -->

### 任务一 · 单卡稀疏 LU

在 [100 个矩阵](task1/tables/x2_100.csv) 中，X2 独立版通过 89 个，cuDSS 的已测配置通过 84 个。两边都通过的 84 个中，X2 热时间更短的有 **84/84**，逐矩阵加速比中位数 **2.02×**。计入首次开销的代理分数后，胜出 **49/84**，中位数 **1.15×**。这批矩阵参与过优化。

固定排序与执行计划，仅替换更新算子。下表是接回完整 LU 后的 FP64 热重分解加求解时间，单位 ms，含主机传输。每格取两台节点各 3 次独立运行的中位数。

| 矩阵 | cuBLAS | CUTLASS 16×32 | 自研融合 | cuBLAS 耗时 / 融合耗时 |
|---|---:|---:|---:|---:|
| `ASIC_100k` | 3.188 | 2.674 | 2.164 | **1.47×** |
| `ASIC_680k` | 4.631 | 4.094 | 3.583 | **1.29×** |
| `G2_circuit` | 6.989 | 5.499 | 4.050 | **1.73×** |
| `twotone` | 3.269 | 2.741 | 2.284 | **1.43×** |

[逐轮实测](task1/tables/op_trials.csv) · [纯乘法和带索引更新](task1/tables/op_summary.csv) · [真实 RHS 验收](app/results/real.csv)。TSOPF 每台 211 列，最大范数后向误差 `7.42e-15`。

### 任务二 · 跨电路完整仿真

取 NGSPICE 47 自带的 ISCAS-85 网表，使用相同的 45 nm BSIM4 模型。按子电路数优先启动，空闲核动态取任务。两组物理核总数相同，GPU 组留一核运行服务。时间含输入、CUDA 初始化、波形写出和服务退出。

| 电路数 | CPU 核数 | 每组轮数 | CPU | CPU + 1 张 H200 | 中位数之比 |
|---:|---:|---:|---:|---:|---:|
| 6 | 4 | 6 | 33.527 s | 25.610 s | **1.31×** |
| 9 | 5 | 6 | 110.918 s | 79.139 s | **1.40×** |
| 10 | 10 | 4 | 336.074 s | 232.914 s | **1.44×** |

[全部 130 批、896 次仿真](v11/results/cases.csv) 的时间网格与本机原版一致，最坏单点误差 **149.949 µV**。部分电路的 Newton 迭代次数也变了。[长尾、负载波动和合批消融](v11/RESULTS.md)

### 任务二 · Public100 单拓扑扫描

| 计时范围 | 基线 | 候选 | 加速比 |
|---|---:|---:|---:|
| [冷启动完整命令](app/results/sweep.csv)，默认 CPU → `--fast` CPU | 696.02 ms | 223.86 ms | 3.11× |
| [常驻仿真](v10/nextsp/tables/joint_runs.csv)，同一预测算法 CPU → CPU + H200 | 128.29 ms | 104.22 ms | 1.23× |
| 常驻加外层调度与校验，同上 | 148.74 ms | 125.55 ms | 1.18× |

**精度限制**　冷启动两组都通过随包脚本 100/100。用归档波形做 [1 mV 双网格复核](app/results/grid.csv)，默认组为 **0/100**，预测组为 **0/100**。归档时间步差异仍待解决。`--fast` 会改变部分数值轨迹，默认关闭。

<!-- results:end -->

## 项目维护

[参与开发](CONTRIBUTING.md) · [数据与安全](SECURITY.md) · [自动检查](https://github.com/newmancai/circuits/actions)

仓库公开提供研究代码、示例和实验统计。原始赛题输入、模型库、参考波形、第三方安装包和运行日志留在本地。

## 版权

Copyright © 2026 东南大学 Yuyang Cai

[版权声明](COPYRIGHT)适用于本项目的原创代码和文档。第三方内容沿用各自的版权和许可说明，包括 [Arm 数学库](v10/compat/arm/LICENSE)。
