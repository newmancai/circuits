# 从日志复核

## 固定版本与复算顺序

`rebuild.py` 首先核对原包清单，并以正常断言模式依次运行分析脚本。Python 标准库即可。清单针对解压后的原始文件字节，若 Git 自动转换行尾，也会出现源文件哈希不一致。请用 ZIP 里的原件校验。

| 复核范围 | 输入，星号为 g0010 或 g0011 | 入口及关键输出 |
|---|---|---|
| 40 个矩阵和全部首轮尝试 | *-formal.tgz | report.py 生成 processes、methods、per_node、failures、summary、coverage 和 crossover |
| 结构、布局、回代、指令与库核函数 | *-controls、*-traces、*-reorder、*-session、*-rescue 等 tgz | experiments.py、detail.py 和 profile_report.py |
| 同形状 GEMM | *-micro.tgz | panels.py 输出 panels 和 panel_processes |
| 后续候选与迭代校正 | *-newpilot、*-bp、*-rhsplus、*-longcpu | adaptive.py 输出 adaptive_controls、predictions、quad_comparison 和 kluir |
| 隔离 CPU 和绑定消融 | *-isolated、*-bindcheck | isolation.py 验证 1,432 个 CPU 和 120 个绑定进程，确认本批 CPU 实验彼此不重叠 |
| 强化库基线与 60 个矩阵 | *-rivals、*-verify60 | extended.py 验证 906 个库尝试和 1,296 个复测，生成 expanded、expanded_coverage、extended_methods 和 verified_rhs |
| 独立 CPU + GPU 初版与发行版 | *-cpupilot、*-probe2、*-mix、*-shipment | backends.py 和 shipping.py 生成 mixed_policy、open_policy 和 open_published |
| 新增 RHS 与原始解 | *-actual.tgz | posted.py 复核全部额外列，区分公开原解与独立校正参考 |
| NGSPICE 原帧 | *-transit.tgz 和 trajectories | real.py 验证帧和参考解摘要，逐帧复核 |
| 结果浏览 | 上述 CSV | dashboard.py 重新生成 explore.html |

输出均带 .csv 后缀。`summary.csv` 只覆盖首轮 40 张。`expanded.csv` 的 gpu 或 cpu 代表逐例最快有效对照，same_cu、same_v10 与 plus 来自相同复测。`expanded_coverage.csv` 分别列出通过数、共同通过数、比值和获胜数。分母为零的组不记加速比。`io`、`first` 和 `resident` 都以毫秒计。`valid=0` 表示至少一次尝试失败，或不满足覆盖要求。`rc=124` 是超时。只在两台机器都得到所需全部有效重复时汇总。部分候选缺失的矩阵没有人为补零。

主版本在两台机器的源清单摘要相同，SHA-256 为 `a5df06781aef6617dc688bd7b7e42bee0277c7a753d4dfa767551ddf972af41b`。GPU SASS 摘要见 executable_sections.csv。V10+ 增量源清单的摘要为 `a06e2f6641af0bfc3ca776596a3fe64006202623dbecc9a04a7969b84b79cb3c`，独立版源清单为 `61b01be9dad7f748f67f63cfa9862f865f55f8db3bc2f4fff0041edac882e181`。这些值指清单文件本身，不是最终分发 ZIP 的摘要。不同链接过程生成的完整可执行文件可能因元数据而不同，不能声称跨节点整个二进制逐字相同。

## 原始记录怎么取

对交付的主结果可直接在包根目录查看，以下命令只输出文本。

```bash
tar -xOf g0010-formal.tgz formal/platform.txt
tar -tf g0010-formal.tgz | grep '/static/twotone--v10--'
tar -xOf g0010-formal.tgz formal/manifest.jsonl | head -n 1
tar -xOf g0011-verify60.tgz sealed/test.result
tar -xOf g0010-shipment.tgz shipment/libraries
```

如要复跑主表，在两台独立目录完成 README 的 `official.sh` 后，分别用以下命令生成新归档。放在单独的分析副本里。`report.py` 校验交付的两台机器名和完整覆盖，换机需先对应修改节点和绑核。请不要将自行改动的试验混入既有基准。

```bash
python3 snapshot.py formal > "$(hostname -s)-formal.tgz"
python3 report.py
```

诊断命令按模块独立运行。`bash post.sh formal 0` 用于第一台，`bash post.sh formal 1` 用于第二台。要求能使用 NVIDIA Nsight Systems。`bash micro.sh micro formal` 复核 cuBLAS 面板。`bash challenge/klu_long.sh rivals longcpu` 可单独延长 KLU 校正对照。只有在覆盖与记录完整时才汇总。

## 结果保留与脱敏

每台节点保留按测试项分开的日志、可用的退出状态、版本摘要和当时的源文件快照。禁止把 failed、timeout 或数值不合格的行当作计时胜利。探查阶段没有统一 manifest 的历史对照，只按日志结束标记、检查项和现有归档核对。部分早期脚本按原目录名写日志，源归档内的历史版本可用于复查当时实现。

交付版裁掉原始 Nsight 会话和机器环境元数据。打包时只复制核时间、网格、寄存器、静态共享内存、图号、短核名和独立 CTA 落点记录，核对清理前后用于计算的查询结果完全一致。未分发任何授权文件、用户私钥、远端二进制或库的运行时。保留节点名和相对工作目录信息以便复核。
