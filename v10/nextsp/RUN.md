# 从源码运行任务二

[研究报告](REPORT.md) · [离线图表](dashboard.html) · [原始输入说明](../publicsrc/task2/README.md)

## 在 H200 节点准备环境

以下命令在解压后的 `H200-Task2` 根目录执行。脚本只在当前目录构建。使用全新目录、普通用户、本机文件系统和可信的模型及输入。包中包括 NGSPICE 47 源码、ISPC 1.30.0 发布包、Public100 模型及参考数据、已有 CPU V2 和新增的代码。构建过程不下载文件。根目录的 `go.sh` 是这份任务二交付的入口。共享工程还保留部分早期脚本，任务一的库、矩阵和构建依赖不属于这个包。

实测系统为 Linux x86-64，Ubuntu 24.04、GCC/G++ 13.3、Python 3.12.3、CUDA 13.2.51、H200 和 Xeon Platinum 8558。需要 AVX-512、GNU Make、Bash、GNU coreutils、tar、taskset、常用 C/C++ 构建工具、OpenSSL 3 的 libcrypto 与头文件。GPU 构建面向 `sm_90`，运行前检查 NVCC、驱动和 `nvidia-smi`。容器中的 `/dev/shm` 至少要能容纳 80,158,720 字节的服务映射和其他临时文件，建议留 256 MiB。四表并发可能同时产生超过 400 个进程，注意容器 PID 限额和输出盘剩余容量。在两个节点上分别解压，避免共享同一套构建文件。

```bash
cd H200-Task2
export CPUS=32-47
export CUDA_HOME=/usr/local/cuda
export CUDA_VISIBLE_DEVICES=0
bash go.sh verify
bash go.sh build
bash go.sh run single
cat single/summary.json
```

`CPUS` 应换成本次分配的连续 16 个物理核，单个节点上的进程共享这些核。确认本地 CPU 与 GPU 的 NUMA 关系，并仅使用分配给你的设备。脚本会在 GPU 测试前检查该设备是否空闲。如果只跑 CPU，可以改用 `bash go.sh build cpu` 和 `bash go.sh run single cpu`。构建时先保存未修改仿真器 `fork47/orig`，再编译 CPU V2、新的 CPU 客户端及独立的 GPU 服务。代码或编译器发生变化后请在新的解压目录重编，避免沿用旧的编译产物。

每条命令使用新的短输出目录名。`single/b0000/test_001_tran.out` 是第一个工况的波形。`single/requests.csv` 为这张表的启动和完成时间。`single/b0000/events.csv` 为 100 行各自的开始、结束和导出时刻。`summary.json` 的 `wall_ms` 包括在本次提交中创建和关闭的 CUDA 服务。外部的 shell、设备预检和二进制校验耗时可再用 `time bash go.sh …` 记录。

## 三种主要对照

```bash
bash go.sh stock original
bash go.sh run optimized cpu
bash go.sh paired pair 6
bash go.sh check pair
```

- `stock` 调用未改动 NGSPICE 的 16 进程 KLU 对照，`v2` 是已有加速 CPU 版。`cpu` 走新等价分组和电容分叉。`dc` 只把直流阶段的长段牛顿迭代交给 GPU。`flow` 还会根据整个服务的负载切换瞬态阶段。`run` 默认 `auto`，单表只用 CPU。
- `paired` 启动一个已就绪的 CUDA 服务，做一次固定顺序预热，之后对八个分支做指定轮数的同机随机顺序测试。每一轮都与第一份原版波形逐字节比较，仅在导出后读取参考结果。查看 `pair/config.json`、`pair/runs.csv`、`pair/b*/cases.csv` 和 `counters.csv`。`full_ms` 是从输入到导出和仿真结束的整批耗时，`outer_ms` 还包括外层入口。`trial=-1` 预热行不参加重复实验中位数。
- `check` 对预热批次 `b000`、`b003`、`b006` 分别跑原版、直流动态和完整动态三套验证，输出到 `pair/official_stock`、`official_dc`、`official_flow`。查看 `verification.csv` 和 `summary.json`。打印顺序是赛方脚本、归档时刻、均匀时刻、与本机原版逐字节一致。预期是 `100 0 0 100`。归档波形与本机原版存在系统差异，详见报告。
- `paired` 的恢复对照固定为 R9。`run` 和 `stream` 默认关闭恢复，保留原版的终止语义。`NX_RECOVERY=7` 仅在仿真器报告步长错误后重算，`8` 依据告警后的迭代量，`9` 还检查物理时间停滞，`10` 补充连续两窗推进过慢的判断，`11` 再加入累计工作估算。`scan` 与 `traffic` 默认使用 R10。`campaign` 为一组固定对照，强制 R10 和 8 张表的开卡门槛。`v2` 无局部恢复选项。重算会改变时间网格，需分别核对默认流程与细步长积分。

## 动态执行和多卡

```bash
CUDA_VISIBLE_DEVICES=0 bash go.sh stream cold12 repeat-12 auto 4
CUDA_VISIBLE_DEVICES=0,1 bash go.sh traffic burst 4 bursts warm
CUDA_VISIBLE_DEVICES=0,1 bash go.sh traffic burstcold 4 bursts cold
CUDA_VISIBLE_DEVICES=0,1 bash go.sh multi stagger 4 async mix 4
CUDA_VISIBLE_DEVICES=0 bash go.sh serial sequence 4
for ids in 0 0,1 0,1,2,3 0,1,2,3,4,5,6,7
do
  CUDA_VISIBLE_DEVICES="$ids" bash go.sh multi "gpu_${ids//,/_}" 4 sync public 4
done
```

`stream` 使用给定队列或重复的原始输入。`auto` 在冷启动队列长度达到 8 张表时异步建立服务，期间最多并发一张 CPU 表，之后最多四张。可用 `NX_BOOT_FLOOR=6` 做单卡短队列的灵敏度测试。`auto` 尊重可见设备数量。想缩短冷启动时可显式选一张卡。`flow` 强制先启动服务，`fixed` 按工况固定分卡并接手瞬态，`dc` 只接手直流。若只想评估当前吞吐，`traffic … warm` 将服务生命周期单列。`traffic … cold` 的每个 GPU 分支都会独立创建和关闭服务。

以下为自定义队列的最小形式。数字表示相对提交起点的毫秒。队列说明在计时前读取，实际网表、模型和波形文件都在计时内读写。给定本地目录须保持 Public100 的拓扑、模型、参数次序和文件名，包括原始 8 行、16 行子集和 100 行全集以及同步变化的 `sweep.csv`。支持的入口限定在当前拓扑的 100 行扫参。通用任意网表需要重新做器件分析与生成结构计划。

```json
[
  {"at_ms": 0, "root": "publicsrc/task2"},
  {"at_ms": 15, "root": "publicsrc/task2"}
]
```

保存为 `queue.json` 后执行 `bash go.sh stream queued queue.json flow 2`。`traffic` 会先生成原版对照和所需的积分交叉检查，再计时，最后核验每个分支的波形。`bursts` 是 12 张不同的派生表，`gentle` 是 8 张，`repeat-12` 是将同一张原始表重新提交 12 次。`multi` 使用同一份 16 核预算，`sync` 同时到达，`async` 在 0、15、50、85 ms 分别到达。`serial` 每次只提交一张表。

## 复现本轮冻结版本

默认 `strict` 保留原版轨迹。`pathchecked1t2` 对应报告中的 `uc1`，借用直流状态、做目标重装配检查、使用 TRTOL 2，并读取代表工况的已接受瞬态步长。此模式会改变时间网格。`pathchecked2t2` 对应 `uc2`。使用这些瞬态提示时保持 `NX_RECOVERY=0`，不要叠加早期的 R10 局部重算。

```bash
export CPUS=32-47 CUDA_VISIBLE_DEVICES=0 NX_RECOVERY=0
NX_MATH=pathchecked1t2 bash go.sh run guided cpu
NX_MATH=pathchecked1t2 bash go.sh run guided_auto engage
NX_MATH=pathchecked1t2 bash go.sh stream requests repeat-16 throughput 4
bash go.sh bench public_test 9 warm one public strict-cpu,mc2-cpu,mc2-ready1,uc9-ready1,uc8-ready1,uc1-cpu,uc1-ready1,uc2-cpu,uc2-ready1,uc3-cpu,uc3-ready1,uc4-cpu,uc4-ready1,uc7-ready1
bash go.sh grade public_test
```

`bench` 每个常驻组只启动一次 CUDA 服务。预热轮号为 −1。`grade` 适用于 `warm one public`，第一项必须是 `strict-cpu`，只对不同的波形摘要各调用一次原公开脚本。查看 `public_test/runs.csv`、`public_test/graded/index.csv` 与 `public_test/service.log`。`wall_ms` 计入外层进程，`single_ms` 是内层整批时间。平台校验和脚本环境准备可另用 shell 的 `time` 计时。

```bash
bash go.sh controls holdG G both
bash go.sh replay matched holdG seedm5t2,seedu1t2,seedu2t2,seedu3t2,seedu8t2,seedu9t2,xu1t2,gpuseedu1t2,gpuseedu2t2,gpuxu1t2
for cards in 0 0,1
do
  export CUDA_VISIBLE_DEVICES="$cards"
  name="run_${cards//,/_}"
  bash go.sh bench "${name}_warm" 5 warm surges holdG uc1-cpu,uc1-ready0,uc1-ready1,uc1-ready4,uc1-alarm4,uc1-loadwake4,mc2-alarm4,uc2-alarm4
  bash go.sh bench "${name}_cold" 5 cold surges holdG uc1-cpu,uc1-engagefixed,uc1-engageall,uc1-engage,uc1-throughput,mc2-throughput
done
```

`controls` 在同一台机器生成所选组的输入与参考。`both` 运行两套细积分。原实验分别在 g0010 运行 `gear5`，g0011 运行 `trap5`，再按输入和输出摘要合并。`replay` 是从网表到波形的完整求解。`surges` 使用 16 张不同表，第一波 8 张，第二波在 665 ms 后到达。为避免跨方法混淆，`bench` 的方法名同时标明数学分支和调度策略。`engage` 和 `throughput` 在冷启动时先接受 CPU 任务，达到队列门槛才建立服务。`notify`、`pressure` 会强制建立服务。

早期实验可用 `bash go.sh scan scan_a novel/100/0 0`，再执行 `bash go.sh campaign replay_a scan_a 3 waves cpu,flow1,flow2`。大批量验证需要较多磁盘空间，遵守节点资源分配。完整包在解压目录可用 `bash go.sh summarize` 重建打包实验的统计表，依赖 Python 3.12 和 NumPy。输出与既有记录分开存放。该入口针对包中归档的固定实验名称。自行跑出的目录请直接查看对应的 CSV、波形和日志。
