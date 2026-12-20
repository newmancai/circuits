# 任务一 · 稀疏 LU

在固定稀疏结构上反复更新数值，测量 FP64 重分解和求解。冷启动、主机传输、常驻和算子时间分别统计。单矩阵 LU 与任务二的整批电路仿真使用各自的计时边界。

| 内容 | 代码与复现 | 结果 |
|---|---|---|
| cuDSS 与 CPU 对照 | [cuDSS](task1-check/README.md) · [CPU](CPU-task1/README.md) | 同目录 CSV |
| 自研求解器 | [V4](task1-solver-V4/README.md) · [V5–V7](task1-V5-V7/METHOD.md) | [V4](task1-solver-V4/RESULTS.md) · [V5–V7](task1-V5-V7/RESULTS.md) |
| 排序和扩展验证 | [V8–V10](task1-V8-V10-source/README.md) | [60 矩阵](task1-V8-V10-source/RESULTS.md) |
| 独立单卡实现 | [X](V10X-starter/README.md) · [X2](V10X2-starter/README.md) · [CUDA 源码](V10X2-starter/x2src) | [100 矩阵](tables/x2_100.csv) · [配对统计](tables/x2_comparison.csv) |
| 算子和多卡 | [协同版](Coop/README.md) · [算子](Coop/operators) · [多卡](Coop/multi) | [算子对照](tables/op_summary.csv) · [多卡对照](tables/mg_summary.csv) |

例如 `ASIC_100k` 在相同 LU 轨迹上的融合更新为 0.728 ms，cuBLAS 乘法加索引更新为 1.689 ms。接回 LU 后包含主机传输的热时间分别为 2.164 与 3.188 ms。融合版本没有独立纯乘法时间。详见 [原始分项](tables/op_trials.csv)。每个版本的测试集合和判定条件见对应说明。

## 复核与运行

八个目录保留各自实验包内的源码、文档和选定统计表。各目录的原始运行说明以解压后的完整包为前提。矩阵、外部依赖包、许可文件、原始日志和部分报告附件未提交，使用授权的本地离线包补齐。`restore.py` 可单独检查 480 个文件，也可以校验完整包并将仓库源码和对应资源放入新目录。使用 Python 3.11 或更高版本。

```bash
python3 task1/restore.py
python3 task1/restore.py /path/to/H200-V10X2-starter.zip work/x2
cd work/x2
bash x2.sh demo
```

`frozen.json` 提供其他版本的包名和 SHA-256，包名为 `H200-<目录名>.zip`。扩展结果在 [tables](tables)，保留失败样本和适用范围。各组速度比要在同时通过的样本上解读。
