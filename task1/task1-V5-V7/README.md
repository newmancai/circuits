# H200 电路稀疏 LU · V5–V7

[实测报告](RESULTS.md) · [五矩阵总表](summary.csv) · [阶段和结构](stages.csv) · [全进程记录](processes.csv) · [数值变化](sequences.csv) · [消融](ablation.csv) · [核时间](kernels.csv) · [V4 慢行](hot_rows.csv)

## 复算已有结果

Python 3.9+，只依赖标准库。解包并在源码目录运行以下命令，发起计算任务之前也可以先看现有结果。

```bash
python3 analysis.py
```

脚本只读取本包中的归档和 CSV。校验 V5–V7 及参考实现的源码哈希，逐次检查误差、重复次数和计时数据，按进程复算加权值。重新生成 summary.csv、stages.csv、processes.csv、sequences.csv、hot_rows.csv、order_scan.csv、kernels.csv、ablation.csv。保留比较所需的原始文件。

- `initial.tgz` 保存 V4 的 H200 计时、Nsight Systems 报告、性能计数器访问失败日志、初始结构扫描和逐行时间。V4 的正式时间取上一轮 [comparison.csv](comparison.csv)。`probe/` 是 V4 插桩快照，使用旧版测试程序及其可选 CKTSO-GPU 对照依赖。
- `g0010-freeze.tgz` 和 `g0011-freeze.tgz` 保存固定源码的交错对照、校验、编译信息与压力测试。原始输入为前次实验同一批 Matrix Market 文件。两份归档可用 `tar -tf` 检查，节点名按所在归档区分。
- `g0010-profile.tgz` 保存单机同一二进制的消融日志、三份图执行节点级 CUDA 时间线、核统计、SASS 中的 DMMA 指令摘录及动态库列表。直接用 Nsight Systems 打开 .nsys-rep 即可查看时间线。不要把插桩或图节点跟踪的时间替代正式计时。
- `order_scan.csv` 基于同一前端的 11 种指定排序编号，用 V5 的分组器做结构预估。CPU 探针的时间包含节点负载及库内运行差异。用于比较构图代价，不作最终多进程性能结论。

## H200 上重新运行

环境为 Linux x86-64、CUDA 13.2、g++ 支持 C++17 和 OpenMP、Bash、Python 3、NVIDIA H200。单进程单卡。当前版本没有 GLU、CKTSO-GPU、PyTorch 和 cuBLAS 依赖。计算阶段使用 CUDA C++，矩阵更新用 NVIDIA WMMA FP64。CPU 前端依赖 CKTSO。cuDSS 是独立基准进程。

压缩包不包含第三方库和许可证。按各自许可在同一目录放置以下文件。

- [CKTSO 固定版本](https://github.com/chenxm1986/cktso/archive/98f4077568a56174737016e771aef624d6efe9dc.zip) 保存为 `cktso-lock.zip`。prepare.py 核对归档 SHA-256 后取出头文件、Rocky 8 库及该归档内的许可证。若上游重新封装导致哈希不一致，可复用已验证安装目录。
- [输入矩阵清单](sources.csv) 对应的十份 SuiteSparse 归档，以 `矩阵名.tar.gz` 保存。保留原始数值和显式零。正式脚本会校验十阵文件的哈希，实际运行五张大阵。单独运行可只准备目标矩阵及有效的 CKTSO 安装。
- 若运行 cuDSS 参考实现，准备 [指定 wheel](versions.txt)，分别保存为 `dss08.whl` 和 `dss10.whl`。

在新目录运行，先选好允许使用且空闲的 GPU。示例卡号 6，需与实际分配一致。

```bash
export DEPS=/path/to/archives
export CUDA_VISIBLE_DEVICES=6
export CKTSO_DIR="$PWD" MTX_DIR="$PWD/mtx" CUDA_HOME=/usr/local/cuda
python3 prepare.py "$DEPS"
bash build.sh
bash build_reference.sh "$DEPS"
source env.sh
./solver "$MTX_DIR/ASIC_100k.mtx" 7 auto 0 8 7 static
bash official.sh new_run
bash profile.sh
```

已有环境也可以直接指定 CKTSO_DIR 目录下的 cktso.h、libcktso.so、cktso.lic，以及 MTX_DIR 下的 mtx 文件。此时跳过 prepare.py。若已展开两个版本的 cuDSS 并放在 DSS_DIR/lib08/nvidia/cu13 和 DSS_DIR/lib10/nvidia/cu13，可用 `bash compile_refs.sh` 替代 build_reference.sh。保留新一轮独立的目录名，profile.sh 在没有 ablate 目录的工作目录启动。

## 参数与适用边界

参数依次为 Matrix Market 文件、版本、选序策略、尾部长度、候选块度数门槛、正式重复的正奇数次数、序列。示例命令如下。

```bash
./solver "$MTX_DIR/ASIC_100k.mtx" 5 0 0 48 7 static
./solver "$MTX_DIR/ASIC_100k.mtx" 6 0 2048 48 7 static
./solver "$MTX_DIR/ASIC_100k.mtx" 7 auto 0 8 7 static
./solver "$MTX_DIR/ASIC_100k.mtx" 7 reuse 0 8 7 static
./solver "$MTX_DIR/ASIC_680ks.mtx" 7 auto 0 8 5 perturb
./solver "$MTX_DIR/twotone.mtx" 7 auto 0 8 5 scaled
```

- V7 的 auto 和 reuse 根据输入属性重新指定内部排序、尾部长度和门槛，自动覆盖位置参数中的尾部与门槛。指定整数排序编号时使用调用者的参数。策略由开发集选定，不读取文件名。复用策略只按一次输入结构决策，不提前查看后续求解结果。
- 结构固定，CSR 索引 32 位，单 RHS，实数一般方阵，FP64。程序拒绝重复坐标、超出索引或预设映射容量的输入。缩放每步复算。前端首次带主元分解，后续冻结主元和图。零或极小主元、非有限值及误差超限会明确失败。没有迭代精化和自动重分析。原子累加顺序允许最后若干位变化。
- 静态输入每次重分解。换值压力测试逐步构造已知解后重建 b。scaled 双边缩放使用 2 的整数次幂。perturb 对每个值施加最大 1.28×10⁻⁸ 的相对扰动。固有零保留。两者均为合成换值，不代表真实 Newton 轨迹。
- 这是研究原型。测试驱动生成确定性 RHS 并用已知解验算。接入任意 RHS 和线上错误恢复仍需额外接口。程序不会调用 cuDSS 替代失败的计算。所有报告中的秒数和毫秒数均为单矩阵单卡延迟。
