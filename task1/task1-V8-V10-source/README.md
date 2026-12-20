# 在 H200 上复跑任务一

[分析与边界](RESULTS.md) · [交互结果](explore.html) · [数据和许可](DATA.md) · [验证清单](VERIFY.md)

完整包可以在 Linux x86-64 上离线构建。精简包用于审阅代码和重算已有日志，不带矩阵压缩包、第三方源码归档或 NGSPICE 二进制帧。两个包目录结构相同，任选一个，不需要覆盖安装。

## 最短路径

在已分配的 H200 节点，新建目录解压完整包并进入 `task1-v810`。需要 Bash、GNU 工具、tar、Python 3.9 或更新版本、GCC/G++ 及 OpenMP、支持 sm_90 的 nvcc 和驱动。实测 CUDA 13.2 与 GCC 13.3。没有 sudo、网络或商业许可证要求。以下命令沿用作业已分配的 GPU。在裸机上先从 `nvidia-smi` 确认哪张卡空闲，再把 CUDA_VISIBLE_DEVICES 设成它的物理编号。

```bash
cd task1-v810
python3 rebuild.py --check
bash run.sh extract
bash run.sh build
bash run.sh bench mtx/twotone.mtx --backend gpu
bash run.sh bench mtx/twotone.mtx --backend gpu --sequence perturb
bash run.sh bench mtx/bcircuit.mtx
bash run.sh solve mtx/add32.mtx rhs/add32.mtx add32_solution.mtx
```

`bench` 给出固定输入、2 次预热、7 次测量的中位数。末行 `io` 是含传输的重分解和单次求解，`resident` 是显存驻留，`first` 是首次，`proxy` 是文档权重估计。单位均为毫秒。可选 `--sequence static|perturb|scaled`。不传 `--backend` 时按结构在 CPU 和 GPU 间选一种，后端会明确打印。想测纯 GPU 请写 `--backend gpu`。仅需 CPU 时用 `bash run.sh build cpu`，选择小矩阵并传 `--backend cpu`。CPU 线程数可通过 `HOST_THREADS=8` 设置。

`solve` 读取用户自己的实数 Matrix Market A 和 B，写出稠密 Matrix Market X。A 须为方阵，coordinate real general 或下三角存储的 symmetric，行列位置不可重复。B 支持 array 或 coordinate real general，最多 256 列且总数不超过 6,400 万。输出路径须不存在，且每一列都须通过有限性与归一化残差检查。任一输入或计算异常会返回非零退出码。索引自 1 开始。单列 B 是最常用路径。多列 B 时 CPU 复用数值因子，GPU 各列分别执行重分解与求解，不宣称是优化后的多 RHS 性能。未提供真实解时不会输出伪造的前向误差。此入口是研究原型，遇到奇异、病态或新数值造成的坏主元可以明确失败。

## GPU 主版本与开发版

`run.sh build` 构建 `v10_open`、`v10_open_wide`、`v10_host` 和两种真实 RHS 程序。它们不依赖 CKTSO、cuDSS 或 GLU。`app/emit.py` 在 stream 目录中生成真实 RHS 和放宽读入维数的驱动，保留原数值内核。独立版的 60 个矩阵结果见 [open_policy.csv](open_policy.csv)。主报告中 V10 与 V10+ 在部分矩阵上使用 CKTSO 的 CPU 前端，需要按下节配置。

- 直接运行 Open 版可用 `source env.sh` 后执行 `./v10_open mtx/twotone.mtx 10 auto 0 8 7 static`。参数依次是矩阵、版本、排序、尾宽、分组阈值、正式轮数和输入序列。auto 会自动设定部分参数。选择手工排序时，可用 amd、metis、scc、sccnd、red、rednd。
- G3_circuit 超过一百万阶，统一入口自动选择 wide 读入器。矩阵与填充规模都受 32 位索引、显存与符号预算限制。没有声称支持任意规模或复数系统。
- 需要在其它 GPU 移植时先检查 `single.cuh` 的 Hopper FP64 MMA 路径。不要只替换架构参数就把低架构二进制当成可用结果。
- 含 CKTSO 的版本在 `solver.cu` 做特征路由，`assignment.h`、`order.h`、`reduce.h`、`cost.h`、`pivot.h` 负责匹配、排序和主元。`planner.h` 生成执行计划。`engine.cuh`、`kernels.cuh`、`panel_v10.cuh`、`single.cuh` 和 `refine.cuh` 负责数值工作。V10+ 基于相同源码，由 `boost/seal.py` 经 delta 和 recovery 生成到独立目录。`small/plan.h` 是 CPU 后端。
- 快速定位代码时可从 `app/list.txt` 开始。以 `RESULTS.md` 和验证后的汇总表为准，带 pilot、screen 或 controls 的文件用于解释机制。

## 复现 V7 到 V10 与库对照

另外取得 [CKTSO CPU 固定提交](https://github.com/chenxm1986/cktso/archive/98f4077568a56174737016e771aef624d6efe9dc.zip)，确认有权使用该包，将原始归档保存为 `archives/cktso-lock.zip`。按 [versions.txt](versions.txt) 下载 cuDSS 0.8.0.10 与 1.0.0.35 CUDA 13 的 wheel，分别保存为 `archives/dss08.whl` 和 `archives/dss10.whl`。构建脚本会核对 SHA-256。商业二进制与授权文件不随本包分发。只跑自研主版本时不用准备 cuDSS。

```bash
export DEPS="$PWD/archives"
export CKTSO_DIR="$PWD" MTX_DIR="$PWD/mtx" DSS_DIR="$PWD"
source env.sh
python3 prepare.py "$DEPS" --ck-only
bash build.sh
for v in 7 8 9 10
do
  ./solver mtx/twotone.mtx "$v" auto 0 8 7 static
done
./cpu mtx/twotone.mtx 48 split
./cpu mtx/twotone.mtx 48 fused
bash build_reference.sh "$DEPS"
CUDSS_GRAPH=1 CUDSS_DETAILS=1 ./ref10 mtx/twotone.mtx keep default
```

整套脚本按 g0010、g0011 的 96 物理核拓扑与 nvidia-smi 的物理卡号组织。必须在同机没有其它实验占用对应卡和 CPU 核时使用。若机器拓扑不同，应按本机作业允许的 CPU 集合修改 taskset 选择。两节点各使用独立的全新目录。不要将既有结果目录当作新任务输出。先设好单个整数形式的 CUDA_VISIBLE_DEVICES，保持上一节的环境设置。

```bash
bash official.sh formal
bash challenge/run.sh rivals formal
bash boost/final.sh sealed formal
./sealed/plus mtx/twotone.mtx 10 auto 0 8 7 static
python3 boost/evaluate.py sealed formal verify60 static physical stress cpu
python3 challenge/isolated.py sealed isolated
bash external/pair.sh actual sealed formal
bash trajectories/run.sh transit formal
```

`official.sh` 运行 40 张的主测试。`challenge/run.sh` 增加库算法和 CPU 融合接口对照。`boost/evaluate.py` 在 60 张上复测。`challenge/isolated.py` 复核不同 CPU 线程预算。`external/pair.sh` 检查追加矩阵的原始 RHS 和发布解，`trajectories/run.sh` 是 NGSPICE 回放。失败会写入日志，脚本跑完不表示每个数值测试都通过。

## 复算已交付结果

用 Python 标准库即可，无需 GPU。请在一份刚解压的副本中运行，命令会重写同名汇总文件，并校验归档、每个记录的来源与失败状态。

```bash
python3 rebuild.py
```

只核对文件哈希时用 `python3 rebuild.py --check`。`MANIFEST.sha256` 用于检查交付时的副本，改过源文件或重新生成了汇总表后应从原包另解一份再核对。主测试和每轮后续实验的日志按节点打包。重新跑的原始目录不会自动覆盖这些归档。新实验建议先查看 `manifest.jsonl`、`records.jsonl` 或 `index.jsonl` 里的退出状态，再按 [验证说明](VERIFY.md) 的文件名另行收集。
