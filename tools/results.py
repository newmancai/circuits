"""Verify the archived experiment tables and regenerate the README highlights."""
import argparse
from collections import defaultdict
import csv
import json
import math
from pathlib import Path
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from v11 import summary

NODES = {"g0010", "g0011"}
CIRCUITS = "c432 c499 c880 c1355 c1908 c2670 c3540 c5315 c6288 c7552".split()
START, END = "<!-- results:start -->", "<!-- results:end -->"


def read(name):
    with (ROOT / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def index(rows, *fields):
    by_key = {}
    for r in rows:
        key = tuple(r[k] for k in fields)
        require(key not in by_key, f"duplicate {fields}: {key}")
        by_key[key] = r
    return by_key


def number(row, field, *, positive=False):
    value = float(row[field])
    require(math.isfinite(value) and (value > 0 if positive else value >= 0),
            f"invalid {field}={value} in {row.get('case', row.get('label', row.get('test')))}")
    return value


def paired(rows, count, field, node="node"):
    expected = {(host, str(rep)) for host in NODES for rep in range(count)}
    require(index(rows, node, "rep").keys() == expected, f"missing or unexpected {field} trial")
    return median(number(r, field, positive=True) for r in rows)


def lu_trials(trials, stored, replay):
    """Check full solver trials and the independent, fixed-plan update trace."""
    table = index(stored, "case", "backend")
    require(len(table) == 40, "expected 8 matrices × 5 operator variants")
    groups = defaultdict(list)
    for r in trials:
        key = r["case"], r["backend"]
        require(r["ok"] == "1" and r["rc"] == "0" and r["cards"] == "1" and
                number(r, "max_eta") <= 1e-10 and number(r, "max_rel2") <= 1e-6,
                f"failed solver validation {key}")
        groups[key].append(r)
    require(groups.keys() == table.keys(), "operator trial groups changed")
    samples = index([r for r in replay if r["subset"] == "all"], "case", "backend", "stage", "node")
    result = {}
    for key, rows in groups.items():
        rec = table[key]
        require(len(rows) == int(rec["processes"]), f"{key} trial count")
        metrics = {k: paired(rows, 3, k) for k in ("io", "resident")}
        for stage, column in (("indexed", "indexed"), ("raw", "product")):
            if key[1] == "fused" and stage == "raw":
                require(not rec[column], "fused update has no standalone multiply")
                continue
            metrics[column] = median(number(samples[*key, stage, host], "p50", positive=True)
                                     for host in NODES)
        for k, value in metrics.items():
            require(math.isclose(value, number(rec, k), rel_tol=1e-10), f"{key} {k} differs from op_summary")
        result[key] = metrics
    return result


def x2_pairs(rows):
    require(len(index(rows, "case")) == 100, "expected 100 distinct X2 matrices")
    for r in rows:
        require(r["cu_valid"] in {"0", "1"} and r["open_valid"] in {"0", "1"},
                f"invalid solver status for {r['case']}")
    counts = [sum(r[k] == "1" for r in rows) for k in ("open_valid", "cu_valid")]
    joint = [r for r in rows if r["open_valid"] == r["cu_valid"] == "1"]
    require(joint, "empty intersection")
    pairs = {}
    reference = index(read("task1/tables/x2_comparison.csv"), "cohort", "method", "baseline", "metric")
    for field in ("io", "proxy"):
        ratios = [number(r, "cu_" + field, positive=True) / number(r, "open_" + field, positive=True)
                  for r in joint]
        wins = sum(x > 1 for x in ratios)
        rec = reference["all", "open", "cu", field]
        require(counts + [len(joint), wins] == [int(rec[k]) for k in ("passed", "baseline_pass", "joint", "wins")]
                and math.isclose(median(ratios), number(rec, "median")), f"X2 {field} summary differs")
        pairs[field] = wins, median(ratios)
    return *counts, len(joint), pairs


def v11_batches(batches, cases):
    """Cross-check individual circuit records against every batch, including the reference."""
    runs = index(batches, "node", "label")
    by_case = index(cases, "node", "label", "name")
    require(len(runs) == 130 and len(by_case) == 896, "incomplete V11 data")
    labels = {k[1] for k in runs}
    require(len(labels) == 65 and runs.keys() == {(n, l) for n in NODES for l in labels},
            "unpaired V11 runs")
    grouped = defaultdict(dict)
    for (node, label, name), r in by_case.items():
        grouped[node, label][name] = r
    require(grouped.keys() == runs.keys(), "orphan V11 case or batch")
    for key, b in runs.items():
        group = grouped[key]
        n = int(b["tasks"])
        require(n in (4, 6, 9, 10) and group.keys() == set(CIRCUITS[:n]), f"wrong case set {key}")
        require(b["mode"] in ("stock", "shared", "local", "gpu"), f"unknown mode {key}")
        gpu = b["mode"] == "gpu"
        wall = number(b, "wall", positive=True)
        require(math.isclose(n / wall, number(b, "throughput")), f"invalid throughput {key}")
        for name, row in group.items():
            ref = by_case[key[0], "ref", name]
            require(row["rc"] == row["over_1mV"] == "0" and row["grid"] == "1"
                    and row["points"] == ref["points"] and int(row["points"]) > 1
                    and row["channels"] == ref["channels"] and int(row["channels"]) > 0
                    and number(row, "mae_V") <= number(row, "max_V") < .001,
                    f"waveform validation failed {key} {name}")
            same = row["raw_sha"] == ref["raw_sha"]
            require(len(row["raw_sha"]) == 64 and row["exact"] == str(int(same)) and (gpu or same),
                    f"raw data mismatch {key} {name}")
        require(number(b, "max_V") == max(number(r, "max_V") for r in group.values())
                and int(b["grid"]) == n and int(b["exact"]) == sum(int(r["exact"]) for r in group.values()),
                f"invalid V11 totals {key}")
        if gpu:
            total = sum(number(r, "gpu_rows") for r in group.values())
            require(0 < total == number(b, "gpu_rows") == number(b, "rows") == number(b, "eval")
                    and 0 <= int(b["mixed_requests"]) <= int(b["requests"])
                    and 0 < int(b["launches"]) <= int(b["requests"]), f"invalid GPU counters {key}")
    for node in NODES:
        require(sum(int(r["channels"]) for r in grouped[node, "ref"].values()) == 471, "output count")
    return summary.render(batches)


def recheck():
    """Keep the new six-deck smoke run separate from the historical distribution."""
    inputs = index(read("docs/recheck/inputs.csv"), "name")
    archive = index(read("v11/results/inputs.csv"), "node", "name")
    settings = json.loads((ROOT / "docs/recheck/settings.json").read_text(encoding="utf-8"))
    names = CIRCUITS[:6]
    require(settings["inputs"] == names and len(settings["cpu_ids"]) == 4 and
            inputs.keys() == {(name,) for name in names}, "wrong six-circuit inputs")
    for name in names:
        for field in ("sha", "model_sha"):
            require(inputs[name,][field] == archive["g0011", name][field], f"input hash differs: {name}")
    modes = index(read("docs/recheck/batches.csv"), "mode")
    cases = index(read("docs/recheck/cases.csv"), "label", "name")
    require(len(cases) == 12 and len(modes) == 2, "incomplete recheck")
    wall = []
    for mode, jobs in (("stock", 4), ("gpu", 3)):
        batch = modes[mode,]
        group = [cases[batch["label"], name] for name in names]
        peak = max(number(r, "max_V") for r in group)
        require(int(batch["jobs"]) == jobs and batch["grid"] == batch["tasks"] == "6"
                and all(r["rc"] == r["over_1mV"] == "0" and r["grid"] == "1" for r in group)
                and peak == number(batch, "max_V") < .001, f"recheck failed: {mode}")
        if mode == "gpu":
            require(0 < int(batch["rows"]) == sum(number(r, "gpu_rows") for r in group),
                    "missing GPU work in recheck")
        wall.append(number(batch, "wall", positive=True))
    cpu, gpu = wall
    return f"原版 **{cpu:.3f} s**，异构 **{gpu:.3f} s**，比值 **{cpu/gpu:.3f}×**。六个电路的时间点都一致，最大绝对偏差 **{peak*1e6:.3f} µV**。"


def public100(sweep, grids, timing):
    groups = defaultdict(list)
    backends = {"public": "ngspice47", "public_fast": "V10-CPU"}
    for r in sweep:
        mode, rep = r["test"].rsplit("_", 1)
        col = "passed" if rep == "0" else "repeat_equal"
        require(r["backend"] == backends[mode] and r["rc"] == "0" and r[col] == "100",
                f"failed Public100 check {r['node']} {r['test']}")
        groups[mode].append(dict(r, rep=rep))
    cold = [paired(groups[k], 3, "wall") for k in backends]
    by_grid = index(grids, "node", "mode", "reference")
    scores = []
    for mode in backends:
        records = [by_grid[node, mode, "archive"] for node in NODES]
        passed = {int(r["dual_pass"]) for r in records}
        require(len(passed) == 1 and all(r["n"] == "100" for r in records),
                f"grid results disagree for {mode}")
        scores.append(passed.pop())
    warm = []
    for key in ("uc1-cpu", "uc1-ready1"):
        rows = [r for r in timing if r["series"] == "trailWarm" and r["pattern"] == "one"
                and r["key"] == key and int(r["rep"]) >= 0]
        require(all(not r["error"] and r["math"] == "pathchecked1t2" and r["lifecycle"] == "warm"
                    and (int(r["gpu"]) > 0) == (key == "uc1-ready1") for r in rows),
                f"wrong configuration {key}")
        warm.append(tuple(paired(rows, 9, k, node="host") for k in ("single_ms", "wall_ms")))
    return cold, scores, warm


def real_rhs():
    measurements = read("app/results/real.csv")
    index(measurements, "node", "case")
    matrix = read("app/results/matrix.csv")
    index(matrix, "node", "test")
    for host in NODES:
        real = [r for r in measurements if r["node"] == host]
        require(sorted(int(r["columns"]) for r in real) == [1, 5, 19, 49, 137] and
                all(r["status"] == "0" and number(r, "eta") <= 1e-10 for r in real),
                f"TSOPF validation failed on {host}")
        public = [r for r in matrix if r["node"] == host and r["rel2"]]
        require(len(public) == 9 and all(r["rc"] == "0" and number(r, "rel2") <= 1e-6 and
                number(r, "max_eta") <= 1e-10 for r in public), f"Public9 validation failed on {host}")
    return max(number(r, "eta") for r in measurements)


def mixed_rows(batches):
    for size, cores, prefix, cpu, gpu, count in (
        (6, 4, "q", "cells", "gcells", 3),
        (9, 5, "b", "stock", "compact", 3),
        (10, 10, "f", "cpu", "gpu", 2),
    ):
        times = []
        for name, mode in ((cpu, "stock"), (gpu, "gpu")):
            rows = [dict(r, rep=str(i)) for i in range(count) for r in batches
                    if r["label"] == f"{prefix}{i+1}-{name}"]
            require(all(r["mode"] == mode and r["plan"] == "cells" and int(r["tasks"]) == size and
                        int(r["jobs"]) + (mode == "gpu") == cores and
                        (mode == "stock" or r["compact"] == "1" and r["wait_us"] == "0")
                        for r in rows), f"resource budget mismatch {name}")
            times.append(paired(rows, count, "wall"))
        a, b = times
        yield f"| {size} | {cores} | {2*count} | {a:.3f} s | {b:.3f} s | **{a/b:.2f}×** |"


def highlights(batches, cases):
    lu = lu_trials(*(read(f"task1/tables/op_{name}.csv") for name in ("trials", "summary", "replay")))
    ours, cu, joint, ratios = x2_pairs(read("task1/tables/x2_100.csv"))
    eta = real_rhs()
    cold, scores, warm = public100(read("app/results/sweep.csv"), read("app/results/grid.csv"),
                                    read("v10/nextsp/tables/joint_runs.csv"))
    operators = []
    for case in ("ASIC_100k", "ASIC_680k", "G2_circuit", "twotone"):
        a, b, c = [lu[case, k]["io"] for k in ("cuBLAS", "CUTLASS16x32", "fused")]
        operators.append(f"| `{case}` | {a:.3f} | {b:.3f} | {c:.3f} | **{a/c:.2f}×** |")
    op_table = "\n".join(operators)
    mixed = "\n".join(mixed_rows(batches))
    peak = max(number(r, "max_V") for r in cases)
    return f"""### 任务一 · 单卡稀疏 LU

在 [100 个矩阵](task1/tables/x2_100.csv) 中，X2 独立版通过 {ours} 个，cuDSS 的已测配置通过 {cu} 个。两边都通过的 {joint} 个中，X2 热时间更短的有 **{ratios['io'][0]}/{joint}**，逐矩阵加速比中位数 **{ratios['io'][1]:.2f}×**。计入首次开销的代理分数后，胜出 **{ratios['proxy'][0]}/{joint}**，中位数 **{ratios['proxy'][1]:.2f}×**。这批矩阵参与过优化。

固定排序与执行计划，仅替换更新算子。下表是接回完整 LU 后的 FP64 热重分解加求解时间，单位 ms，含主机传输。每格取两台节点各 3 次独立运行的中位数。

| 矩阵 | cuBLAS | CUTLASS 16×32 | 自研融合 | cuBLAS 耗时 / 融合耗时 |
|---|---:|---:|---:|---:|
{op_table}

[逐轮实测](task1/tables/op_trials.csv) · [纯乘法和带索引更新](task1/tables/op_summary.csv) · [真实 RHS 验收](app/results/real.csv)。TSOPF 每台 211 列，最大范数后向误差 `{eta:.3g}`。

### 任务二 · 跨电路完整仿真

取 NGSPICE 47 自带的 ISCAS-85 网表，使用相同的 45 nm BSIM4 模型。按子电路数优先启动，空闲核动态取任务。两组物理核总数相同，GPU 组留一核运行服务。时间含输入、CUDA 初始化、波形写出和服务退出。

| 电路数 | CPU 核数 | 每组轮数 | CPU | CPU + 1 张 H200 | 中位数之比 |
|---:|---:|---:|---:|---:|---:|
{mixed}

[全部 {len(batches)} 批、{len(cases)} 次仿真](v11/results/cases.csv) 的时间网格与本机原版一致，最坏单点误差 **{peak*1e6:.3f} µV**。部分电路的 Newton 迭代次数也变了。[长尾、负载波动和合批消融](v11/RESULTS.md)

### 任务二 · Public100 单拓扑扫描

| 计时范围 | 基线 | 候选 | 加速比 |
|---|---:|---:|---:|
| [冷启动完整命令](app/results/sweep.csv)，默认 CPU → `--fast` CPU | {cold[0]*1000:.2f} ms | {cold[1]*1000:.2f} ms | {cold[0]/cold[1]:.2f}× |
| [常驻仿真](v10/nextsp/tables/joint_runs.csv)，同一预测算法 CPU → CPU + H200 | {warm[0][0]:.2f} ms | {warm[1][0]:.2f} ms | {warm[0][0]/warm[1][0]:.2f}× |
| 常驻加外层调度与校验，同上 | {warm[0][1]:.2f} ms | {warm[1][1]:.2f} ms | {warm[0][1]/warm[1][1]:.2f}× |

**精度限制**　冷启动两组都通过随包脚本 100/100。用归档波形做 [1 mV 双网格复核](app/results/grid.csv)，默认组为 **{scores[0]}/100**，预测组为 **{scores[1]}/100**。归档时间步差异仍待解决。`--fast` 会改变部分数值轨迹，默认关闭。"""


def update_block(original, block):
    require(original.count(START) == original.count(END) == 1 and original.index(START) < original.index(END),
            "expected one README results block")
    return original.split(START)[0] + START + "\n\n" + block + "\n\n" + END + original.split(END)[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true", help="regenerate summary.csv and the README section")
    mode.add_argument("--check", action="store_true", help="fail if published numbers are stale")
    mode.add_argument("--show", action="store_true", help="print the report without changing files")
    args = parser.parse_args()
    batches = read("v11/results/batches.csv")
    cases = read("v11/results/cases.csv")
    regenerated = v11_batches(batches, cases)
    require(recheck() in (ROOT / "docs/RESULTS.md").read_text(encoding="utf-8"),
            "docs/RESULTS.md disagrees with the independent six-circuit run")
    block = highlights(batches, cases)
    if args.show:
        print(block)
        return
    readme = ROOT / "README.md"
    updates = {ROOT / "v11/results/summary.csv": regenerated,
               readme: update_block(readme.read_text(encoding="utf-8"), block)}
    for path, content in updates.items():
        if content != path.read_text(encoding="utf-8"):
            require(args.write, f"stale {path.name}, run make reports")
            path.write_text(content, encoding="utf-8", newline="\n")
    print("Verified LU trials, X2 pairs, Public9, TSOPF, Public100 and V11 batches + cases.")


if __name__ == "__main__":
    try:
        main()
    except (KeyError, OSError, ValueError) as e:
        sys.exit(f"Result audit failed: {e}")
