# 单卡电路稀疏 LU 原型 · 复现说明

先读 [实验报告](RESULTS.md)。[comparison.csv](comparison.csv) 同时给出 V3、V4、两版 cuDSS 和 CKTSO 的代表性数据。[results.csv](results.csv) 详细列出 V3 的计时。[runs.csv](runs.csv) 和 [levels_runs.csv](levels_runs.csv) 是进程记录。

仓库根目录为 V4 源码，`v3_source` 为原始 V3 主对照源码快照。两版分别实测，报告不按矩阵挑最快实现拼榜。原型只支持实数方阵、FP64、一般 LU、32 位索引、单 RHS、单张 H200。测试程序读取规范的外部 Matrix Market 文件，假定无重复项且维数在样例范围内。用于验证算法，尚无生产级通用 API。

## 不使用 GPU 复算

Python 3.9 及以上，只用标准库。保持报告文件同级的七个 tgz，不必手工展开。脚本读取日志，重算核验、计时及几何平均，不调用求解器。

```bash
python3 report.py
```

- `g001?-results.tgz` 是 V3 三方交错实测和小阵换值复验。归档中的 paired/env 记录源码与对照二进制哈希。两机均每个后端每阵三个进程，每次执行前检查物理卡是否有其他计算进程。
- `g001?-levels.tgz` 是 V4 三进程独立复测、源码哈希和两个换值序列。V4 顺序在三方交错实验之后。
- `g001?-dev.tgz` 收录开发版、48 线程 CPU 及早期换值结果。V1 只有一个进程和三轮计时，V2 仅五阵，作为开发线索。两轮曾有其他测试同时运行的静态数据全数排除。V3 大阵换值用同一计算路径的早期正确性记录，无换值速度结论。
- `audit.tgz` 是 g0010 的 CPU 地址校验、直接搜索消融和 CKTSO-GPU 失败日志。CPU 校验以同一组因子模式和不同地址求值方法逐位对照，另用原方程和已知解进行独立数值验算。
- `scores.py` 里的 archive 入口仅用于工作区中上一次试验，依赖相邻 task1 的两个 CSV。重算本次结果用 report.py 即可。

## 在 H200 上重新编译

Linux x86-64，g++ 和 gcc 支持 C++17，CUDA 13.2，Bash、Python 3、nvidia-smi。选择已获准且空闲的一张 H200。使用依赖时请遵循各自许可。压缩包不带许可文件、第三方求解器二进制和矩阵。以下文件放在一个本地依赖目录。

1. [CKTSO 固定提交](https://github.com/chenxm1986/cktso/archive/98f4077568a56174737016e771aef624d6efe9dc.zip) 保存为 `cktso-lock.zip`。[CKTSO-GPU 固定提交](https://github.com/chenxm1986/cktso-gpu/archive/1823f2d55206614dcb43dfb9531a29e8e235c7cf.zip) 保存为 `cktgpu-lock.zip`。比较程序链接两者，自研路径只使用前者分析、选主元和导出结构。
2. [sources.csv](sources.csv) 的十个 SuiteSparse 归档，各自保留原来的 `矩阵名.tar.gz`。解压和归档均核对 SHA256。原工作区的目录为 task1/matrices。
3. 如需重建 cuDSS，按 [versions.txt](versions.txt) 中的链接和文件名准备两份 wheel。原工作区的 CUDA 对照可直接复用已经生成的 extra、bench10 和同目录十张 mtx。

```bash
export DEPS=/path/to/archives
export CKTSO_DIR="$PWD" MTX_DIR="$PWD/mtx" CUDA_HOME=/usr/local/cuda
export CUDA_VISIBLE_DEVICES=6
python3 prepare.py "$DEPS"
bash build.sh
bash build_reference.sh "$DEPS"
export LD_LIBRARY_PATH="$PWD:$CKTSO_DIR:${LD_LIBRARY_PATH:-}"
./solve "$MTX_DIR/rajat13.mtx" levels 16 0 7 static
```

工作目录中已有授权库时也可直接设 CKTSO_DIR 指向含 libcktso.so、cktso.h、cktso.lic 的目录，将 cktso-gpu.h、libcktsogpu.so 放在源码目录。设 MTX_DIR 指向含十张矩阵及原 cuDSS 程序的目录。此时只需运行 build.sh，跳过 prepare.py 和 build_reference.sh。

## 复现 V3 与 V4

每次输出目录取不同名称。新进程间不并发。若设置多个 GPU，compare.sh 会拒绝启动。

```bash
# 从包根目录执行，先复测 V3
cp cktso-gpu.h libcktsogpu.so v3_source/
(
  cd v3_source
  bash build.sh
  bash compare.sh paired
)
# 回到根目录运行 V4、CPU、数值压力序列
MODES=levels PROCS=3 bash suite.sh v4
MODES=cpu THREADS=48 PROCS=3 bash suite.sh cpu48
MODES=levels SEQ=perturb TRIALS=3 bash suite.sh variable
MODES=levels SEQ=scaled TRIALS=3 bash suite.sh scale
```

命令行参数依次是矩阵文件、后端、CKTSO 请求线程数、CKTSO 排序编号、正奇数计时次数和输入序列。默认排序 0。host 做 CPU 地址审计。cpu 使用 CKTSO 独立重分解和求解。vendor 调用 CKTSO-GPU。search 对每次稀疏更新二分寻址。gpu 使用区间编码。rank 额外构建秩位图。dots 只适用于小型依赖图。auto 根据运算量选择 dots 或 rank。levels 在 auto 基础上替换回代调度。

`scaled` 采用二的整数次幂做双侧缩放，`perturb` 对每个值施加最大 1.28×10⁻⁸ 的相对扰动。两组也逐步改变已知解并重建 b。两者都是合成的数值压力序列，测试中保留显式零和矩阵结构。对于任意新输入，零主元、极小主元、非有限数值、设备等待超限或误差不合格会使测试失败。没有静默回退，未完成动态重新选主元、精化和自动恢复。
