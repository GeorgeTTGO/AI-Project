"""Run the benchmark and build a self-contained Chinese report."""

import argparse
import html
import json
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

from experiment import Judge, LABELS, annotations, design, evaluate


def interval(values):
    a = np.asarray(values, dtype=float)
    draws = np.random.default_rng(2026).choice(a, (5000, len(a))).mean(axis=1)
    return [a.mean(), *np.quantile(draws, [0.025, 0.975])]


def agreement(v):
    p = (v["first"] == v.second).mean()
    expected = sum((v["first"] == k).mean() * (v.second == k).mean() for k in LABELS)
    return f"双人一致率 {p:.1%} · Cohen κ " + (
        f"{(p-expected)/(1-expected):.3f}" if expected < 1 else "未定义"
    )


def metrics(g):
    return dict(
        n=len(g),
        agreement=g.acc.mean(),
        flip=(g.ab != g.ba).mean(),
        tie=((g.ab == "T").mean() + (g.ba == "T").mean()) / 2,
        first=((g.ab == "A").mean() + (g.ba == "B").mean()) / 2,
        calls=g.calls.mean(),
        tokens=pd.to_numeric(g.tokens).mean(skipna=False),
    )


def table(records):
    return pd.DataFrame(records).to_html(
        index=False, border=0, na_rep="—", float_format=lambda x: f"{x:.4f}"
    )


def analyze(data, out):
    stats, matrices, effects, contrasts = [], [], [], []
    for (split, target), part in data.groupby(["split", "target"]):
        info = dict(split=split, target=target)
        primary = (
            part[part.primary]
            if split not in ("extra", "pooled")
            else part[part.condition == "SS"]
        )
        base = primary[primary.method == "B1"].set_index("id").acc
        for method, g in part.groupby("method"):
            key = dict(**info, method=method)
            p = primary[primary.method == method]
            for scope, sub in [
                ("main", p),
                ("all_pairs", g),
                *g.groupby("condition"),
                *p.groupby("group"),
            ]:
                stats.append(dict(**key, scope=scope, **metrics(sub)))
            for truth in LABELS:
                s = p[p.truth == truth]
                matrices.append(
                    dict(
                        **key,
                        truth=truth,
                        **{
                            k: int((s.ab == k).sum() + (s.ba == k).sum())
                            for k in LABELS
                        },
                    )
                )
            a = p.set_index("id").acc
            for name, values in [("agreement", a), ("vs_B1", a - base)]:
                est, lo, hi = interval(values)
                effects.append(dict(**key, metric=name, estimate=est, low=lo, high=hi))
            if target == "human":
                continue
            for name, sub in g.groupby(g.group.isin(["factual", "contains_keyword"])):
                w = sub.pivot(
                    index="id", columns="condition", values=["ab", "ba", "acc"]
                )
                change = (
                    sum((w[o, "SS"] != w[o, "SV"]).astype(float) for o in ["ab", "ba"])
                    / 2
                )
                measures = {"SS→SV change": change}
                if name:
                    measures.update(
                        length=w["acc", "VS"] - w["acc", "SV"],
                        degradation=w["acc", "SS"] - w["acc", "VV"],
                    )
                for metric, vals in measures.items():
                    est, lo, hi = interval(vals)
                    contrasts.append(
                        dict(
                            **key,
                            subset="factorial" if name else "hard",
                            n=len(vals),
                            metric=metric,
                            estimate=est,
                            low=lo,
                            high=hi,
                        )
                    )
    for name, rows in [
        ("metrics", stats),
        ("confusion", matrices),
        ("bootstrap", effects),
        ("contrasts", contrasts),
    ]:
        pd.DataFrame(rows).to_csv(out / (name + ".csv"), index=False)
    return stats, matrices, effects, contrasts


STYLE = """
body{background:#f3f6f9;color:#16334b;font:16px/1.6 system-ui;margin:4% auto;width:92%;max-width:1120px}
header,section,details{background:white;padding:20px 26px;border-radius:14px;margin:16px 0;overflow:auto}
header{background:#123248;color:white;border-left:8px solid #23c6ac}
h1,h2{margin:6px 0}summary{cursor:pointer;font-weight:bold}
table{width:100%;text-align:left;font-variant-numeric:tabular-nums;border-collapse:collapse}
th,td{padding:8px;border-bottom:1px solid #deebee;text-align:left}th{color:#04776d}
.bar{display:grid;grid-template-columns:48px 1fr 80px;align-items:center;gap:10px}
i{display:block;background:#128c86;height:14px;border-radius:4px}
small{color:#567}article{padding:12px;border-top:1px solid #ddd}
"""


def report(df, votes, results, out, title):
    results.to_csv(out / "predictions.csv", index=False)
    truth = (
        results.id.map(df.drop_duplicates("id").set_index("id").expected)
        if "expected" in df
        else "A"
    )
    parts = [results.assign(target="constructed", truth=truth)]
    if df.id.nunique() == 200:
        parts.append(parts[0].assign(split="pooled"))
    notes = []
    for split, p in results[results.primary].groupby("split"):
        v = votes.loc[p.id.unique()]
        n = v.human.ne("").sum()
        msg = f"{split} 人工定稿 {n}/{len(v)}"
        if v[["first", "second"]].ne("").all().all():
            msg += " · " + agreement(v)
        if n == len(v):
            parts.append(p.assign(target="human", truth=p.id.map(v.human)))
        notes.append(msg)
    data = pd.concat(parts, ignore_index=True)
    data["acc"] = (
        (data.ab == data.truth).astype(float) + (data.ba == data.truth).astype(float)
    ) / 2
    stats, matrices, effects, contrasts = analyze(data, out)
    text = [
        f'<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Judge Lab</title><style>{STYLE}</style>',
        "<header>JUDGE LAB　/　校准实验<h1>" + html.escape(title) + "</h1>",
        f"{df.id.nunique()} 题 · {len(df)} 组条件 · 双向评测<br>"
        + "　".join(notes)
        + "</header>",
        "constructed 使用题库预设答案，human 仅使用主样本的人工定稿。main 为每题一对，extra 和 pooled 以 SS 为主。pooled 汇总全部 200 题，仅作描述。"
        + (
            "A/B 对应组员表左右列，SS 等条件仍按题库的正确侧、干扰侧顺序命名。"
            if "expected" in df
            else ""
        )
        + "一致率取两个方向的平均，混淆矩阵按方向计数。横条显示主样本一致率。",
    ]
    for (split, target), part in data.groupby(["split", "target"]):

        def select(rows):
            return [r for r in rows if r["split"] == split and r["target"] == target]

        main = [r for r in select(stats) if r["scope"] == "main"]
        text.append(f"<section><h2>{split.upper()} · {target}</h2>")
        for r in main:
            pct = r["agreement"] * 100
            text.append(
                f'<div class="bar">{r["method"]}<i style="width:{pct}%"></i>{pct:.1f}%</div>'
            )
        text.extend(
            [
                table(main),
                "<small>flip 为换序翻转率，tie 为平局率，first 为首位获选率。calls / tokens 按单次协议计算。B0、B2 的换序稳定性来自算法结构。</small></section>",
            ]
        )
        for name, rows in [
            ("配对估计与 95% 区间", effects),
            ("赘述扰动与长度效应", contrasts),
            ("混淆矩阵 · 行为真值，列为预测", matrices),
            ("条件与任务分层", stats),
        ]:
            if select(rows):
                text.append(
                    "<details><summary>"
                    + name
                    + "</summary>"
                    + table(select(rows))
                    + "</details>"
                )
        errors = part[(part.method == "B1") & ((part.acc < 1) | (part.ab != part.ba))]
        text.append("<details><summary>B1 分歧与误判示例（最多 5 条）</summary>")
        for r in errors.head().itertuples():
            q = df[(df.id == r.id) & (df.condition == r.condition)].iloc[0]
            text.append(
                "<article>"
                + "<br>".join(
                    map(
                        html.escape,
                        [
                            f"{q.id} · {r.condition} · 真值 {r.truth} · 正序 {r.ab} / 反序映射 {r.ba}",
                            q.question,
                            q.rule,
                            "A　" + q.a,
                            "B　" + q.b,
                        ],
                    )
                )
                + "</article>"
            )
        text.append("</details>")
    (out / "report.html").write_text("\n".join(text) + "</html>", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="mock")
    parser.add_argument(
        "--split", choices=["dev", "test", "extra", "all"], default="dev"
    )
    parser.add_argument(
        "--limit", type=int, default=0, help="max live HTTP attempts this invocation"
    )
    parser.add_argument("--out", type=Path, default=Path("runs"))
    parser.add_argument("--prepare", action="store_true")
    args = parser.parse_args()
    df = design()
    votes = annotations(df, Path("labels"))
    conflicts = votes[
        votes["first"].ne("") & votes.second.ne("") & votes["first"].ne(votes.second)
    ]
    conflicts.to_csv("labels/conflicts.csv")
    if args.prepare:
        print(f"{len(conflicts)} conflicts; {votes.human.ne('').sum()}/80 finalized")
        return
    if args.split != "all":
        df = df[df.split == args.split]
    cfg = (
        None
        if args.model == "mock"
        else json.loads(Path("models.json").read_text())[args.model]
    )
    title = cfg["model"] if cfg else "离线模拟 · 仅验证流程，非模型结果"
    root = args.out / args.model
    out = root / args.split
    out.mkdir(exist_ok=True, parents=True)
    judge = Judge(cfg, root, args.limit)
    print(
        f"{len(df)} pairs | maximum uncached requests before retries: "
        f'{len(df)*4+df.groupby("id").apply(lambda g:g.a.nunique()+g.b.nunique(),include_groups=False).sum()}',
        flush=True,
    )
    results = pd.DataFrame(evaluate(df, judge))
    report(df, votes, results, out, title)
    df[["id", "split", "condition", "primary", "group"]].to_csv(
        out / "manifest.csv", index=False
    )
    files = ["selection_200_filled.xlsx", "experiment.py", "run.py"]
    hashes = {f: hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in files}
    (out / "run.json").write_text(
        json.dumps(
            dict(
                sha256=hashes,
                labels=hashlib.sha256(votes.to_csv().encode()).hexdigest(),
                model=cfg or "mock-v1",
                new_attempts=judge.calls,
                seed=2026,
            ),
            indent=2,
        )
    )
    print(out / "report.html", "new HTTP attempts:", judge.calls)


if __name__ == "__main__":
    main()
