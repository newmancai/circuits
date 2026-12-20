# SPICE H200

本仓库收录 H200 电路仿真研究的两项任务。

- [任务一 · 稀疏 LU](task1/README.md) 收录 CPU、cuDSS、自研单卡及多卡求解器、真实 LU 轨迹算子对照和结果表。
- [任务二 · 批量 NGSPICE](v10/nextsp/REPORT.md) 收录 Public100 基线、实验分支和统计摘要。
- [任务二 · V11 跨电路仿真](v11/RESULTS.md) 在十个 ISCAS-85 电路中验证静态参数复用、精确缓存与 H200 就绪合批。[运行方法](v11/README.md)

## 统一入口

在 Linux 上按[安装说明](app/README.md)准备源码包。只需一次构建，随后按输入内容识别模式。输出路径须为新路径。

```bash
python3 spicex install
python3 spicex A.mtx --rhs b.mtx -o x.mtx
python3 spicex amp.cir -o amp-results
python3 spicex public100.sp -o sweep-results
python3 spicex c432.net c499.net c880.net c1355.net -o mixed-results --fast --explain
```

默认保留原有仿真数值路径。`--fast` 可用经过验证的专用实现，浮点舍入、收敛轨迹或步长可能变化。`--explain` 输出选择和回退记录。矩阵求解支持多右端项。当前 X2 服务于独立矩阵，电路仿真的牛顿循环在 NGSPICE 内完成。[验收结果与限制](app/RESULTS.md)

## 任务二单拓扑基线

使用 16 个物理核和一张已就绪的 H200。两台节点独立各重复 9 轮，用同一种数学方法比较后端。

| Public100 执行方式 | 仿真中位数 | 包含外层调度与校验 |
|---|---:|---:|
| CPU | 128.29 ms | 148.74 ms |
| CPU 与常驻 H200 | 104.22 ms | 125.55 ms |

使用 `pathchecked1t2` 会调整步长。公开验证脚本通过 100/100，归档波形的 1 mV 双网格检查为 0/100，本机原版也为 0/100。需要保留原始轨迹时选默认 `strict`。这组性能只覆盖固定拓扑，常驻时间不含首次 CUDA 初始化。

[实验报告](v10/nextsp/REPORT.md) · [操作说明](v10/nextsp/RUN.md) · [逐轮对照](v10/nextsp/tables/joint_runs.csv) · [精度摘要](v10/nextsp/tables/trail_accuracy.csv)

## 任务二复现

仓库只保存源码和结果表。赛题输入、参考波形、模型库、第三方安装包和原始日志留在本地。持有上一版运行包时，在仓库根目录生成一个独立运行目录。工具会检查输入包及源码摘要。

```bash
python3 restore.py /path/to/H200-SPICE-Task2-Run.zip work/base
cd work/base
bash go.sh verify
export CPUS=32-47 CUDA_VISIBLE_DEVICES=0
bash go.sh build
NX_MATH=pathchecked1t2 bash go.sh run guided cpu
bash go.sh bench baseline 9 warm one public strict-cpu,mc2-cpu,mc2-ready1,uc1-cpu,uc1-ready1
bash go.sh grade baseline
```

物理核和 GPU 编号按本机资源分配选择。完整原始实验复核另需本地完整包。保留各个文件中的上游版权和许可说明，包括 [Arm 数学库](v10/compat/arm/LICENSE)。仓库保持私有，尚未指定对外开源许可证。
