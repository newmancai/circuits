# V11 · 同模型跨电路实测

取 [NGSPICE 47 发布包](https://ngspice.sourceforge.io/download.html) 中 `examples/klu/Circuits/85` 的十个无 `_ann` 后缀 ISCAS-85 网表。网表由 UIC VLSI 组的 spicegen 生成，使用同一份 PTM 45 nm HP 模型，BSIM4.7。它们是公开的晶体管级基准，和比赛 Public100 的单拓扑参数扫描分开统计。保留各自的电源、激励、工艺参数、GMIN、容差及 1 ps / 1 ns 设置。运行时仅调整模型路径、统一选择 KLU，将 `.print tran` 指定的全部电压写成双精度 RAW。

## 方法

- 每份输入拥有独立的 NGSPICE 进程和 Newton 循环。CPU 负责限制电压、结二极管、积分、装配、KLU、收敛、退步及波形输出。保留独立的状态历史、稀疏结构、数值因子和误差控制。
- `generate.py` 从固定 SHA-256 的 BSIM4.7 源码第 1004 至 3832 行抽出本征 DC 电流、导数和电荷计算。共享表按这个计算段读取的 189 个模型、尺寸、实例与温度字段逐字节比较，忽略指针和电路节点号。仅测试指定 PTM 模型和未在仿真中修改模型参数的输入。表项按需上传，服务在一批任务内存活。
- `local` 和 `shared` 对等价类、是否需要电荷、限幅后的 Vds/Vgs/Vbs 做完整位模式比较。槽位冲突或忙时重新计算，未做电压量化。一个进程只跑一个电路，`cross` 为本次命中由另一进程写入的记录数，调度时序会影响该计数。
- `gpu` 先收集每个电路本次就绪的器件，服务按轮转顺序取每个进程至多一个请求，拼成一次 CUDA 启动。回到相应 CPU 后再次执行同一限幅并逐条验证键值，按原始顺序写回。可混合需要和无需电荷的线程，键内单独带分支标志。`--batch 1` 仍在同一服务执行同样的 GPU 数学。`--compact` 仅传回下游读取的字段。FP64，关闭 FMA 收缩，设备数学库的舍入可能改变收敛轨迹。
- `static` 用原始列表轮转静态分配，`fifo` 空闲即取下一个，`cells` 读取网表按子电路实例数从多到少排序，空闲即取下一个。没有读取原版计时或参考波形来决定顺序。这里所有输入同一时刻可用。调度比较包含此前识别出的重负载，另单列去掉耗时最长的 c7552 的九电路实验。

## 复现

要求 Linux x86-64、Python 3.11+、GCC/G++、GNU Make、flex、bison、CUDA 13 和 H200。将完整源码包放在 `archives/ngspice-47.tar.gz`，在仓库根目录和新建的工作目录执行。先确认 CPU、GPU 编号可用，按分配修改示例绑核范围。脚本不会清空以前的结果，重跑需使用新的工作目录。两节点分开执行。

```bash
bash v11/build.sh
bash v11/build.sh compact
taskset -c 32-47 python3 -B v11/run.py ref all --jobs 10
taskset -c 64-73 python3 -B v11/run.py shared10 all --mode shared --jobs 10
CUDA_VISIBLE_DEVICES=0 taskset -c 36-46 python3 -B v11/run.py g10 all --mode gpu --jobs 10
bash v11/schedule.sh forward
CUDA_VISIBLE_DEVICES=2 bash v11/micro.sh forward
CUDA_VISIBLE_DEVICES=1 bash v11/compare.sh forward
CUDA_VISIBLE_DEVICES=0 bash v11/full.sh 2
CUDA_VISIBLE_DEVICES=4 bash v11/queue.sh forward
CUDA_VISIBLE_DEVICES=2 taskset -c 16-20 python3 -B v11/resident.py
python3 -B v11/collect.py results --complete
```

第二台将 `forward` 换为 `reverse`，`full.sh 2` 换为 `full.sh 1`。完整组的 `f` 使用相同 10 核预算，GPU 版 9 个客户端和 1 个服务核。`g10` 为探路组，使用 10 客户端另加服务核。`b` 使用 5 核，`s` 使用 4 核，`m` 为 4 客户端另留 1 核。`serial` 只用 1 核。原始记录在 `work/runs/<标签>`。开发时不同对照系列分配到不同核和 GPU，时间有重叠，共用主机内存和频率预算。复现实验允许串行分组。

## 时间和误差

`results/*-build.sha256` 记录加入压缩选项前的首版构建，`*-build-compact.sha256` 对应当前源码。当前不带 `compact` 参数仍能构建原始 824 字节布局。若要核对首版文件的逐字节摘要，可在独立副本用 `git apply --unidiff-zero v11/results/original.patch` 还原最初的两个脚本。实际二进制摘要还受构建时间与路径影响。

`q` 从同一批十个电路中按文件列表取前六个，固定 4 核预算比较纯 CPU 四进程和三个客户端加一个 GPU 服务核，分别执行静态、FIFO 和按实例数优先的动态分配。`resident.py` 在同一个服务内跑四次完整四电路混合，客户端每轮退出。首轮预热，其余三轮为常驻。每台 `work/resident/warm.csv` 的 `session_s` 为整个会话耗时，不能按行求和。可在 `work/resident/service.csv` 核对会话处理量。

`wall` 从读取电路、准备输入前计到最后一个子进程和需要的服务退出，包含整批 CUDA 初始化和退出、等待、传输、RAW 写入关闭。Python 解释器启动、参数检查、编译、统计、校验与持久化刷盘在计时之外。`job_wall_sum_s` 是并发任务耗时之和。`ready` 含服务准备，`dispatch_s` 内含设备事件和合批等待，不能相加计算总时间。`cases.csv` 中的 `start` 和 `end` 从同一批次起点计。

`audit.py` 检查进程状态、仿真中止、信号集合、终止时间、单调性和有限性，校对客户端和 CUDA 处理行数。`exact` 按时间与数值数据的原始字节计算，忽略文件日期。波形分别在两边所有原始时间点上线性插值，记录两方向较大的全信号平均绝对误差和最坏单点绝对误差。`over_1mV` 统计两方向超过 1 mV 的采样对数。该阈值是本次工程检查，未套用比赛验证器。对照为相同配置的原版 NGSPICE，未声称验证了连续时间物理真值。
