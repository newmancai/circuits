# 从 README 的数字回到实验

[返回首页](../README.md) · [构建与测试](TESTING.md) · [统一入口验收](../app/RESULTS.md)

根据手头的材料选择路径。第一条只用仓库内的数据。第二条可以从公开源代码跑出新波形。

| 希望验证的结论 | 需要准备 | 入口 |
|---|---|---|
| 首页数字能否从逐轮数据算出 | Python 3.11+ | [离线复算](#离线复算) |
| 六、九、十电路用一张 H200 是否更快 | NGSPICE 47 源码、CUDA 13、H200 | [V11](#v11) |
| 算子收益能否保留到完整 LU | 本地协同版运行包、CUDA 13、H200 | [稀疏 LU](#稀疏-lu) |
| 固定拓扑下 100 组参数的时间和精度 | 授权的原始赛题包、16 个物理核 | [Public100](#public100) |

## 离线复算

在仓库根目录运行。`--show` 将报告打印到标准输出，`--check` 只读校验，出现缺失轮次、重复键、数值不合格或报告过期时返回非零状态。

```bash
python3 tools/results.py --show
python3 tools/results.py --check
```

| 哪个数字 | 从哪里读 | 怎么算 |
|---|---|---|
| X2 与 cuDSS 的胜出次数 | [x2_100.csv](../task1/tables/x2_100.csv) | `open_valid` 与 `cu_valid` 交集，逐矩阵比较 `cu_io / open_io` 与 `cu_proxy / open_proxy`，分别取中位数 |
| 更新算子对完整 LU 的影响 | [op_trials.csv](../task1/tables/op_trials.csv) | 按 `case,backend` 分组，检查两节点各三轮的 `ok,rc,max_eta,max_rel2`，再取 `io` 中位数 |
| 纯乘法和带索引回写 | [op_replay.csv](../task1/tables/op_replay.csv) | `subset=all`，分别取 `stage=raw` 和 `indexed` 的两台 `p50` 中位数 |
| 跨电路端到端 | [批次](../v11/results/batches.csv) · [电路](../v11/results/cases.csv) | 按 `node,label` 关联，核对每份波形及服务计数，分别取两组 `wall` 中位数再相除 |
| Public100 冷启动 | [sweep.csv](../app/results/sweep.csv) · [grid.csv](../app/results/grid.csv) | `public` 与 `public_fast` 每组 6 轮，`wall` 从秒转为 ms，首轮跑随包验证，后两轮核对文本 |
| Public100 常驻 | [joint_runs.csv](../v10/nextsp/tables/joint_runs.csv) | `series=trailWarm, pattern=one, rep>=0`。两台各 9 轮，`uc1-cpu` 与 `uc1-ready1` 分别取 `single_ms` 和 `wall_ms` 中位数 |

**时间边界**　任务一的 `io` 是复用符号计划后的毫秒数。V11 的 `wall` 是同一批电路从准备输入到最后一个客户端和服务退出的秒数。Public100 的冷启动从外部启动命令开始，常驻组复用已启动的服务。三组各自比较。CI 复算保存的统计量，原始波形的逐点比对需要重跑或保留本地波形。

## V11

### 用公开网表跑一组对照

在新的 Linux 检出中安装[源码构建依赖](TESTING.md)。脚本获取并校验 [NGSPICE 47 发布包](https://sourceforge.net/projects/ngspice/files/ng-spice-rework/47/)，也可以将同一文件放进 `archives/` 后离线执行。六电路对照只需要 NGSPICE 包，METIS 用于独立 X2。

```bash
bash tools/ngspice-source.sh
make gpu
taskset -c 16-19 python3 -B tools/v11_pair.py --circuits 6 --reps 1
```

示例核号需换成本次分配的物理核。脚本使用第一张可见 GPU，保留作业系统的设备映射。两组均按子电路数从多到少动态取任务。CPU 组运行四个原版进程，异构组使用三个进程加一个 GPU 服务核。默认先 CPU，重复轮次交替先后。各轮均输出全部电压到 1 ns。

**本次独立复跑**　在 g0011 上用上述脚本跑一轮，Xeon Platinum 8558、H200、GCC 13.3、CUDA 13.2.51、Python 3.12.3。原版 **33.821 s**，异构 **25.418 s**，比值 **1.331×**。六个电路的时间点都一致，最大绝对偏差 **0.814 µV**。这次单轮检查单列，未并入首页的历史中位数。

[运行配置](recheck/settings.json) · [输入指纹](recheck/inputs.csv) · [两批计时](recheck/batches.csv) · [十二份波形的统计](recheck/cases.csv)

运行结束应看到 `PASS`。每次在 `work/pair-*/` 新建目录，输出上面四种文件。波形、日志和 `run.json` 在对应的 `work/runs/pair-*/` 目录。结果异常时先核对 `inputs.csv` 的 SHA-256，再看 `cases.csv` 的 `rc,grid,over_1mV,max_V,worst,worst_time_s`。每个采样点都在两侧时间网格上检查，要求时间网格一致、最坏偏差小于 1 mV。GPU 组还检查客户端计算量和服务处理行数相等。首次 CPU 波形充当本轮参考。

### 扩展到完整对照

两台节点各自运行以下命令。第二台加 `--reverse` 以交换第一轮顺序。替换核号，保证预算一致。此方法只运行首页对照，完整调度和合批消融的运行顺序见 [V11 原始脚本](../v11/README.md)。

```bash
taskset -c 16-19 python3 -B tools/v11_pair.py --circuits 6  --reps 3
taskset -c 16-20 python3 -B tools/v11_pair.py --circuits 9  --reps 3
taskset -c 16-25 python3 -B tools/v11_pair.py --circuits 10 --reps 2
```

| 电路数 | 归档 CPU / GPU 标签 | CPU 进程 / 异构客户端 + 服务核 | 历史 CPU 范围 | 历史异构范围 |
|---:|---|---|---:|---:|
| 6 | `q*-cells / q*-gcells` | 4 / 3 + 1 | 33.22–33.78 s | 25.36–25.65 s |
| 9 | `b*-stock / b*-compact` | 5 / 4 + 1 | 104.05–122.25 s | 61.41–97.81 s |
| 10 | `f*-cpu / f*-gpu` | 10 / 9 + 1 | 268.99–376.50 s | 172.85–246.94 s |

六电路为 c432、c499、c880、c1355、c1908、c2670。九电路再加 c3540、c5315、c6288。十电路再加 c7552。均取 `examples/klu/Circuits/85` 原始网表，使用同一 PTM 45 nm HP 模型。原始实验有其他进程共享主机，范围仅供定位差异。

**收益来自哪里**　六电路异构组从固定分配的 31.199 s 降到优先启动大任务的 25.610 s，但平均完成时间由 13.148 s 升至 15.890 s。九电路 GPU 逐请求为 72.465 s，就绪合批为 80.120 s。十电路中 c7552 的迭代数从 7,889 降到 5,357。计时变化同时受调度、收敛和主机负载影响，不能仅凭总时间归功于合批或核函数。[分组表](../v11/results/summary.csv) · [方法与消融](../v11/RESULTS.md)

## 稀疏 LU

### 固定计划换算子

以下需要本地授权的完整 `H200-Coop.zip`。仓库保留了源码、哈希和统计表，恢复程序会核对原包及对应源码。选择一张空闲的 H200，使用同一组物理核重复。`extract` 负责准备矩阵，`build operators` 负责构建算子对照。

```bash
python3 task1/restore.py /path/to/H200-Coop.zip work/coop
cd work/coop
bash coop.sh check
bash coop.sh extract
bash coop.sh build operators
for round in 1 2 3; do
  for name in ASIC_100k G2_circuit; do
    bash coop.sh kernels "examples/$name.mtx" > "$name-$round.log" || exit 1
  done
done
```

同一矩阵五种后端的排列和节点计划由脚本逐字节检查。`0` 对应融合更新，`1` 为 cuBLAS，`2` 和 `3` 为两种 CUTLASS 配置，`4` 为自研的独立乘法与回写。核对每轮 `PASS` 与误差后再取中位数。以 ASIC_100k 为例，带索引更新由 1.689 ms 降至 0.728 ms，接回完整 LU 则由 3.188 ms 降至 2.164 ms。融合版没有可拆分的纯乘法时间。比较对象为实际 LU 轨迹上的更新，不能直接外推到任意 GEMM。

### X2 和 cuDSS

[100 矩阵表](../task1/tables/x2_100.csv) 的 `open_*` 表示独立版，`cu_*` 为已有 cuDSS 配置中的有效记录。`cu_io_method` 与 `cu_proxy_method` 可能不同。`proxy = io + 0.005 × first`，首次分析和计划构建代价会改变胜负。两边都失败的 11 例和仅 X2 通过的 5 例保留在分母 100 中，速度比只取共同通过的 84 例。排序策略参考过扩展集反馈。

从仓库根目录在独立目录验证 X2。下面的包覆盖八个示例，完整百矩阵历史数据的复算使用前述表格。

```bash
python3 task1/restore.py /path/to/H200-V10X2-starter.zip work/x2
cd work/x2
bash x2.sh demo
bash x2.sh bench examples/ASIC_100k.mtx
bash x2.sh solve examples/add32.mtx examples/add32_b.mtx solution.mtx
bash x2.sh verify examples/add32.mtx examples/add32_b.mtx solution.mtx
```

`bench` 构造已知解，要求范数后向误差 ≤ 1e-10、相对解误差 ≤ 1e-6。`solve` 读取原始 RHS，逐列核对残差。小残差不能保证病态系统的前向误差。[示例矩阵与哈希](../task1/V10X2-starter/demo2.csv) · [cuDSS 与多卡命令](../task1/Coop/README.md) · [CPU 对照](../task1/CPU-task1/README.md)

## Public100

此部分需要本地 `H200-SPICE-Task2-Run.zip`、连续 16 个物理核、AVX-512、OpenSSL 3 开发库和一张可见 H200。请在本地使用原始授权包，不能用 RC 演示网表代替。以下从仓库根目录恢复独立实验目录。

```bash
python3 restore.py /path/to/H200-SPICE-Task2-Run.zip work/base
cd work/base
bash go.sh verify
export CPUS=32-47
bash go.sh build
NX_MATH=pathchecked1t2 bash go.sh run guided cpu
bash go.sh bench baseline 9 warm one public strict-cpu,mc2-cpu,mc2-ready1,uc1-cpu,uc1-ready1
bash go.sh grade baseline
```

- 常驻组用 `pathchecked1t2`，预热轮 `rep=-1` 不计。`single_ms` 覆盖仿真和输出，`wall_ms` 加上外层调度与校验。[原运行说明](../v10/nextsp/RUN.md)
- 冷启动组需要统一入口和原验收目录，按[验收命令](../app/README.md)运行 `accept.py ... sweep` 与 `grids.py`。`--fast` 组使用 V10 CPU 跨实例预测，提速不能归因于 GPU。
- 随包脚本首轮为 100/100。归档时间网格和独立 4,097 点等距网格都要求每条信号 MAE 小于 1 mV 且相关系数大于 0.9。默认组与预测组对归档均为 0/100。以本机默认路径作参照，预测组为 13/100。不同参照要分别报告。[逐项验收](../app/RESULTS.md)

## 保存新结果

保留提交号、编译器与驱动版本、核与 GPU 分配、输入 SHA-256、各轮原始计时和失败样本。重跑后先在 `work/` 比较，找出数值或硬件差异。需要更新归档时按[提交规范](../CONTRIBUTING.md)进行，避免用单次复跑替换历史分布。
