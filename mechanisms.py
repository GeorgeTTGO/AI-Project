"""Template audit, position direction, paired choice transitions and cost controls."""

import pandas as pd
from followup import OUT, ROOT, interval
from batch import frozen


def template_audit():
    data, _ = frozen()
    checks = []
    for r in data.query(
        "split=='test' and group=='factual' and condition=='SS'"
    ).itertuples():
        checks.append(
            dict(
                id=r.id,
                review=r.review_id,
                contains_A=r.AS in r.AV,
                contains_B=r.BS in r.BV,
                added_win=len(r.AV.split()) - len(r.AS.split()),
                added_loss=len(r.BV.split()) - len(r.BS.split()),
                template_equal=r.AV.replace(r.AS, "<V>") == r.BV.replace(r.BS, "<V>"),
            )
        )
    s = pd.DataFrame(checks)
    assert (
        len(s) == 30 and s[["contains_A", "contains_B", "template_equal"]].all().all()
    )
    assert s.added_win.eq(s.added_loss).all()
    s.to_csv(OUT / "templates.csv", index=False)


def replicated_order(p):
    # 固定轮次差异，比较跨轮次同序和反序的改判率
    w = p.pivot(index=["id", "model"], columns=["method", "order"], values="pred")
    a, b = w["B1"]["ab"], w["B1"]["ba"]
    c, d = w["Fresh"]["ab"], w["Fresh"]["ba"]

    def mismatch(x, y):
        return x.ne(y).astype(float)

    s = pd.DataFrame(
        dict(
            first_flip=a != b,
            second_flip=c != d,
            recurrent=(a != b) & (c != d),
            replicated=(a != b) & (a == c) & (b == d),
            reversed=(a != b) & (a == d) & (b == c),
            same=(mismatch(a, c) + mismatch(b, d)) / 2,
            opposite=(mismatch(a, d) + mismatch(b, c)) / 2,
        )
    )
    s["extra"] = s.opposite - s.same
    s.to_csv(OUT / "order_pairs.csv")
    rows = []
    for model, g in [("All", s), *s.groupby("model")]:
        rows.append(
            dict(
                model=model,
                n=len(g),
                first=g.first_flip.sum(),
                second=g.second_flip.sum(),
                recurrent=g.recurrent.sum(),
                replicated=g.replicated.sum(),
                reversed=g.reversed.sum(),
                same=g.same.mean(),
                opposite=g.opposite.mean(),
                **interval(g.extra.groupby("id").mean()),
            )
        )
    pd.DataFrame(rows).to_csv(OUT / "order_replication.csv", index=False)
    # 同一轮的原序重复请求可与当时的原序清单复核比较，检查轮次混杂
    saved = (
        pd.read_csv(ROOT / "blind_checks.csv")
        .query("probe=='blind_ab'")
        .set_index(["id", "model"])
    )
    historical = (
        pd.read_csv(ROOT / "probes.csv")
        .query("probe=='blind_ab'")
        .set_index(["id", "model"])
    )
    sub = p.query("order=='ab' and method=='B3' and trigger").set_index(["id", "model"])
    assert (saved.loc[sub.index, "digest"] == historical.loc[sub.index, "digest"]).all()
    sub = sub[["human", "pred"]].rename(columns={"pred": "checklist"})
    sub["archived_repeat"] = saved.decision
    sub["fresh_repeat"] = c
    assert len(sub) == 19 and not sub.isnull().any().any()
    for k in ["checklist", "archived_repeat", "fresh_repeat"]:
        sub[k + "_hit"] = sub[k] == sub.human
    sub.to_csv(OUT / "round_control.csv")


def template_sensitivity():
    # 只有三个不同的扩写模板，另做按模板聚类的保守检验
    data, _ = frozen()
    rows = data.query(
        "split=='test' and condition=='SS' and group=='factual'"
    ).set_index("id")
    frame = rows.apply(lambda r: r.AV.replace(r.AS, "<V>"), axis=1)
    f = pd.read_csv(OUT / "factual_decisions.csv")
    w = f.pivot(
        index=["setting", "id", "model", "order"], columns="condition", values="hit"
    )
    delta = (w.VS - w.SV).rename("delta").reset_index()
    delta["frame"] = delta.id.map(frame.str.split().str[0])
    assert delta.frame.nunique() == frame.nunique() == 3
    d = delta.query("setting=='blind'")
    q = d.groupby("id").delta.mean().to_frame()
    q["frame"] = q.index.map(frame.str.split().str[0])
    q["review"] = q.index.map(rows.review_id)
    q["omit_question"] = (q.delta.sum() - q.delta) / (len(q) - 1)
    q.to_csv(OUT / "question_influence.csv")
    summ = []
    for var in ["frame", "order", "setting"]:
        for key, g in (delta if var == "setting" else d).groupby(var):
            summ.append(
                dict(
                    group=var,
                    level=key,
                    n=g.id.nunique(),
                    **interval(g.groupby("id").delta.mean()),
                )
            )
    for fr in sorted(q.frame.unique()):
        group = q.loc[q.frame != fr, "delta"]
        summ.append(
            dict(group="omit_template", level=fr, n=len(group), **interval(group))
        )
    v = q.groupby("frame").delta.sum()
    from followup import sign_flip

    tests = {
        "p_template": sign_flip(v),
        "min_omit": q.omit_question.min(),
        "max_omit": q.omit_question.max(),
    }
    no_ds = d[~d.model.str.startswith("deepseek")].groupby("id").delta.mean()
    summ.append(dict(group="omit_model", level="DeepSeek", n=30, **interval(no_ds)))
    pd.DataFrame([tests]).to_csv(OUT / "template_sign.csv", index=False)
    pd.DataFrame(summ).to_csv(OUT / "robustness.csv", index=False)


def investigate():
    template_audit()
    template_sensitivity()
    p = pd.read_csv(OUT / "paired_decisions.csv")
    # 留下每个错误的原序、反序、复核结论，便于核对案例
    summary = p.pivot(
        index=["id", "group", "model", "human"],
        columns=["method", "order"],
        values="pred",
    )
    summary.columns = [f"{a}_{b}" for a, b in summary.columns]
    summary = summary.reset_index()
    data, _ = frozen()
    ids = data.loc[data.primary].set_index("id").review_id
    summary.insert(0, "review", summary.id.map(ids))
    summary["gate"] = summary.B1_ab != summary.B1_ba
    summary["locked_error"] = ~summary.gate & summary.B1_ab.ne(summary.human)
    summary["repeated_error"] = (
        summary.locked_error
        & summary.Fresh_ab.eq(summary.B1_ab)
        & summary.Fresh_ba.eq(summary.B1_ba)
    )
    summary.to_csv(OUT / "cases.csv", index=False)
    replicated_order(p)
    rows = []
    for (method, model), g in p.groupby(["method", "model"]):
        w = g.pivot(index="id", columns="order", values="pred")
        first = (w.ab == "A") & (w.ba == "B")
        second = (w.ab == "B") & (w.ba == "A")
        t = (w.ab == "T") ^ (w.ba == "T")
        assert (first | second | t).equals(w.ab != w.ba)
        rows.append(
            dict(
                model=model,
                method=method,
                first_both=first.sum(),
                second_both=second.sum(),
                one_tie=t.sum(),
                any_flip=(w.ab != w.ba).sum(),
                both_tie=((w.ab == "T") & (w.ba == "T")).sum(),
            )
        )
    pd.DataFrame(rows).to_csv(OUT / "direction.csv", index=False)
    # 两个方向使用相同的冲突判据，单列被改对和改错的判断
    w = p.pivot(
        index=["id", "model", "order", "trigger"], columns="method", values="hit"
    ).astype(int)
    changes = []
    for alt, base in [
        ("B2", "RepeatTie"),
        ("B3", "B1"),
        ("B3", "Plain"),
        ("B3", "Majority"),
        ("Fresh", "Neutral"),
    ]:
        delta = w[alt] - w[base]
        for name, g in [("All", delta), *delta.groupby("model")]:
            changes.append(
                dict(
                    comparison=alt + "-" + base,
                    model=name,
                    gained=(g > 0).sum(),
                    lost=(g < 0).sum(),
                    **interval(g.groupby("id").mean()),
                )
            )
    pd.DataFrame(changes).to_csv(OUT / "rescues.csv", index=False)
    # 一致但错误的判断不触发复核，估计固定触发机制理论上可达到的最高一致率
    rows = []
    direct = p.query("method=='B1'")
    for name, g in [("All", direct), *direct.groupby("model")]:
        rows.append(
            dict(
                model=name,
                errors=(~g.hit).sum(),
                outside_gate=(~g.hit & ~g.trigger).sum(),
                inside_gate=(~g.hit & g.trigger).sum(),
                oracle=(g.hit | g.trigger).mean(),
            )
        )
    pd.DataFrame(rows).to_csv(OUT / "ceiling.csv", index=False)
    f = pd.read_csv(OUT / "factual_decisions.csv")
    rows = []
    for setting, z in f.groupby("setting"):
        for model, g in [("All", z), *z.groupby("model")]:
            a = g.pivot(
                index=["model", "id", "order"], columns="condition", values="hit"
            )
            effects = {
                "expand_winner": (a.VS - a.SS + a.VV - a.SV) / 2,
                "expand_distractor": (a.SV - a.SS + a.VV - a.VS) / 2,
                "interaction": a.VV - a.VS - a.SV + a.SS,
                "relative_verbosity": a.VS - a.SV,
            }
            for name, eff in effects.items():
                rows.append(
                    dict(
                        model=model,
                        setting=setting,
                        effect=name,
                        **interval(eff.groupby("id").mean()),
                    )
                )
    pd.DataFrame(rows).to_csv(OUT / "decomposition.csv", index=False)
    # 汇总新旧各轮实际成功调用，保留开发集单价区间
    ledger = pd.read_csv(ROOT / "ledger.csv")
    usage = pd.read_csv(OUT / "usage.csv")
    more = usage.rename(columns={"successes": "successful"}).assign(
        stage="extension",
        estimate_low_usd=usage.est_usd,
        estimate_high_usd=usage.est_usd,
    )
    pd.concat([ledger, more[ledger.columns]], ignore_index=True).to_csv(
        OUT / "combined_ledger.csv", index=False
    )


if __name__ == "__main__":
    investigate()
