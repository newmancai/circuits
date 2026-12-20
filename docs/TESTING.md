# 测试与持续集成

[首页](../README.md) · [实验复现](RESULTS.md) · [CI 记录](https://github.com/newmancai/spice-h200/actions/workflows/ci.yml) · [手动验证](https://github.com/newmancai/spice-h200/actions/workflows/native.yml)

| 目标 | 运行位置 | 检查内容 |
|---|---|---|
| `make check` | 本机或 GitHub 托管 Linux | Python 单元测试、统计复算、任务一冻结源码摘要、文档链接和文件检查 |
| `make test-cpu` | 已构建的 Linux 工作树 | KLU 多列解、重复坐标、异常输入、NGSPICE 波形和失败批次清理 |
| `make test-gpu` | H200 工作树 | X2 已知解与独立验证器、两个真实 BSIM4 电路对原版的逐点误差、GPU 服务计数 |
| `python3 tools/v11_pair.py` | H200 工作树 | 六电路同核预算的整批墙钟和误差，详见[复现指南](RESULTS.md#v11) |

## 离线检查

Python 3.11 以上，仅用标准库。Git 检出可直接执行 `make check`。没有 Make 时按顺序执行下列命令。无需网表、网络、编译工具链或显卡。

```bash
python3 -B -m unittest discover -s tests -v
python3 -B tools/results.py --check
python3 -B task1/restore.py
python3 -B tools/check_tree.py
```

`test_*.py` 测试格式识别、参数展开、错误恢复、逐列残差、波形验证、统计完整性等。其余的 `native_*.py` 显式运行。缺少二进制、硬件或数值超限会使对应套件失败。请保留 Python 断言。

## 选择一种构建

Linux x86-64。在全新检出中选择一条路径。系统版和源码版的 `work/orig` 指向不同程序，切换时使用单独检出，保留已有数据。作业分配需允许使用 `taskset`。运行时请只使用可信输入。

### 发行版 CPU

```bash
sudo apt-get update
sudo apt-get install -y git make python3 g++ ngspice libsuitesparse-dev
make cpu-system
make test-cpu
```

使用系统 SuiteSparse KLU 和 ngspice。Python CLI 也支持 `python3 spicex install --system-cpu`。此时 `--explain` 显示 `backend=ngspice-system`，可用 `ngspice -v` 核对版本。历史性能表采用下方的固定源码版本，显示 `backend=ngspice47`。

### NGSPICE 47 源码版

```bash
sudo apt-get update
sudo apt-get install -y git build-essential python3 bison flex curl
bash tools/ngspice-source.sh
make cpu
make test-cpu
```

无外网时手动将原始发布包放在 `archives/ngspice-47.tar.gz`。脚本先核对现有文件，缺失时才会尝试下载。SHA-256 和可选依赖见[安装说明](../app/README.md)。构建日志保存在 `work/configure.log`、`work/make.log`。构建并行度可达 16，资源受限时请预留内存。

### H200

在源码版环境继续。需要 CUDA 13、`nvcc`、兼容的 GCC/G++、可用的 `/dev/shm` 和一张授权的 H200。`make test-gpu` 需要至少三个可用 CPU 核和 `archives/metis-5.1.0.tar.gz`。编译不需要赛题数据。

```bash
nvidia-smi
make gpu
make test-cpu test-gpu
```

- X2 测试直接调用独立求解器，验证 2,048 阶三对角方程的全 1 解，最大解偏差小于 1e-11。它也运行单独的 CPU 验证器。
- 电路测试执行 c432 与 c880 的默认和 `--fast` 两条路径，要求 GPU 确实处理两个电路、没有 CPU 重试、信号和时间区间相符，双向插值最坏偏差小于 1 mV。该测试不对机器负载敏感的加速比设门槛。
- 发行版与源码版 CPU 测试均用 `1 − exp(−t/RC)` 校验充电曲线。R 为 500、1,000 或 2,000 Ω，C 为 1 pF。每个采样点允许绝对差小于 1 mV。一个异常工况必须使整批拒绝发布。

## GitHub Actions

[CI](../.github/workflows/ci.yml) 在向 `main` 推送、创建或更新 PR、手动运行时触发。Python 3.11 和 3.13 分别执行离线检查和 shell 语法检查，另一个 Ubuntu 24.04 作业安装发行版软件包并执行 CPU 集成测试。作业只读取仓库，不使用集群密钥、原始赛题包或参考波形。

[Native validation](../.github/workflows/native.yml) 只接受手动触发。在 Actions 中选择目标，或在已授权的本地终端执行下列命令之一。

```bash
gh workflow run native.yml --ref main -f target=ngspice-47
gh workflow run native.yml --ref main -f target=h200
```

`ngspice-47` 在 GitHub 托管机校验发布包并编译。`h200` 默认关闭，适用于已有隔离的临时自托管执行器。管理员可为该仓库配置可信的 `self-hosted, linux, x64, h200` 标签、只读 `SPICEX_ARCHIVES` 目录和作业授权的可见设备，再将仓库变量 `H200_CI_ENABLED` 设为 `true`。目录中只需要 NGSPICE 47 和 METIS 5.1.0 发布包。工作流先检查 `main` 与启用变量，无需配置时保留关闭状态，直接在已分配的节点运行上方 Make 目标。

**边界**　托管 CI 通过只证明该提交在相应软件环境中通过功能与归档检查。H200 实机结果、Public100 的外部验证和多卡吞吐要分别列出设备、输入与测试记录。机器耗时波动不会触发误报。

## 常见问题

| 现象 | 处理 |
|---|---|
| `output already exists` | 换一个未占用的输出文件或目录。程序保留已有数据 |
| `stale README.md` | 先检查相关 CSV 改动。确认记录正确后执行 `make reports`，检查差异并重新运行 `make check` |
| `Local version mismatch` | 用 `git diff` 对照冻结的实验源码，新增变体放在独立目录 |
| `missing work/bin/x2` | 检查 METIS 文件与编译日志，核对 `nvcc` 可用后执行 `make gpu` |
| GPU 组出现回退 | 查看 `--explain` 和 `work/service.log`，核对分配的核数、GPU、模型和共享内存 |
| 下载失败 | 离线放置与文档 SHA-256 一致的原始包。不要关闭摘要校验 |
