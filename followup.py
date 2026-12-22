"""Offline evaluation of the frozen follow-up plan in EXTENSION.md."""

from collections import Counter
import hashlib
import json
from pathlib import Path
import numpy as np
import pandas as pd

from extend import make_payload, design, OUT, RAW, price
from batch import frozen, MODELS

ROOT = Path("results")
SEED = 20261222
ORDERS = ("ab", "ba")


def sign_flip(values):
    # 所有题级差值都是 1/8 的整数倍，用动态规划枚举精确零分布
    z = np.asarray(values) * 8
    assert np.allclose(z, z.round())
    dist = Counter({0: 1})
    for value in z.round().astype(int):
        next_dist = Counter()
        for score, n in dist.items():
            next_dist[score + value] += n
            next_dist[score - value] += n
        dist = next_dist
    return sum(n for score, n in dist.items() if abs(score) >= abs(z.sum())) / (
        2 ** len(z)
    )


def interval(values):
    v = np.array(values)
    means = np.random.default_rng(SEED).choice(v, (10000, len(v))).mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return dict(estimate=v.mean(), low=lo, high=hi)


def majority(a, b, c):
    if a == b or a == c:
        return a
    return b if b == c else "T"


def validate_new():
    expected = design()
    df = pd.read_csv(RAW)
    assert len(df) == len(expected) == 1680 and df.status.eq("ok").all()
    identities = {"deepseek-flash-1017": "deepseek-v4-1-flash-261017"}
    assert (df.prompt + df.completion == df.tokens).all()
    assert df.decision.isin(["A", "B", "T"]).all()
    for r in df.itertuples():
        args = expected.pop((r.model, r.id, r.condition, r.probe))
        body = make_payload(*args)
        assert (
            hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
            == r.digest
        )
        assert r.returned == identities.get(r.model, r.model)
    df["usd"] = df.apply(price, axis=1)
    df["exceeds_192"] = df.completion > 192
    df.groupby("model").agg(
        successes=("id", "size"),
        attempts=("attempts", "sum"),
        tokens=("tokens", "sum"),
        est_usd=("usd", "sum"),
        over_192=("exceeds_192", "sum"),
    ).to_csv(OUT / "usage.csv")
    return df.set_index(["model", "id", "condition", "probe"]).to_dict("index")


def protocols(new, d, v):
    # 历史的 B1 判断决定是否触发第三次调用，所有复核策略共享触发集合
    orig = (
        pd.read_csv(ROOT / "probes.csv")
        .set_index(["model", "id", "probe"])
        .to_dict("index")
    )
    check = (
        pd.read_csv(ROOT / "blind_checks.csv")
        .set_index(["model", "id", "probe"])
        .to_dict("index")
    )
    rec = []
    for r in d[d.primary].itertuples():
        for model in MODELS:
            for order, other in [("ab", "ba"), ("ba", "ab")]:
                a = orig[model, r.id, "blind_" + order]
                b = orig[model, r.id, "blind_" + other]
                c = new[model, r.id, r.condition, "standard_" + order]
                neutral = new[model, r.id, r.condition, "neutral_" + order]
                assert a["digest"] == c["digest"]
                x, y, z = (t["decision"] for t in (a, b, c))
                trigger = x != y

                def add(method, decision, used):
                    rec.append(
                        dict(
                            id=r.id,
                            group=r.group,
                            model=model,
                            order=order,
                            method=method,
                            trigger=trigger,
                            pred=decision,
                            human=v.at[r.id, "human"],
                            hit=decision == v.at[r.id, "human"],
                            tie=decision == "T",
                            calls=len(used),
                            tokens=sum(t["tokens"] for t in used),
                            usd=sum(price(dict(t, model=model)) for t in used),
                        )
                    )

                add("B1", x, [a])
                add("Fresh", z, [c])
                add("Neutral", neutral["decision"], [neutral])
                add("RepeatTie", x if x == z else "T", [a, c])
                add("B2", x if not trigger else "T", [a, b])
                add("Plain", z if trigger else x, [a, b, c] if trigger else [a, b])
                add("Majority", majority(x, y, z), [a, b, c] if trigger else [a, b])
                if trigger:
                    k = check[model, r.id, "blind_check_" + order]
                    add("B3", k["decision"], [a, b, k])
                else:
                    add("B3", x, [a, b])
    p = pd.DataFrame(rec)
    p["flip"] = p.groupby(["model", "id", "method"]).pred.transform("nunique") > 1
    assert len(p) == 3840
    for method in ["B1", "B2", "B3"]:
        old = (
            pd.read_csv(ROOT / "blind_predictions.csv")
            .query("method==@method")
            .set_index(["model", "id"])
        )
        now = p[p.method == method].pivot(
            index=["model", "id"], columns="order", values="pred"
        )
        assert (
            old.loc[now.index, ["ab", "ba"]].values == now[["ab", "ba"]].values
        ).all()
    p.to_csv(OUT / "paired_decisions.csv", index=False)
    summary = []
    for model, g in [("All", p), *p.groupby("model")]:
        for method, sub in g.groupby("method"):
            summary.append(
                dict(
                    model=model,
                    method=method,
                    agreement=sub.hit.mean(),
                    flip=sub.flip.mean(),
                    coverage=1 - sub.tie.mean(),
                    accuracy_given_decision=sub[~sub.tie].hit.mean(),
                    calls=sub.calls.mean(),
                    tokens=sub.tokens.mean(),
                    usd_1000=sub.usd.mean() * 1000,
                    conflict_hits=sub[sub.trigger].hit.sum(),
                    conflict_orders=sub.trigger.sum(),
                )
            )
    pd.DataFrame(summary).to_csv(OUT / "equal_calls.csv", index=False)
    wide = p.pivot(
        index=["model", "id", "order"], columns="method", values="hit"
    ).astype(float)
    picks = p.pivot(index=["model", "id", "order"], columns="method", values="pred")
    piv = picks.assign(
        prompt_change=picks.Fresh != picks.Neutral, round_change=picks.Fresh != picks.B1
    )
    piv.groupby("model")[["prompt_change", "round_change"]].mean().to_csv(
        OUT / "stability.csv"
    )
    return wide


def expansions(new, d):
    rows = []
    for model in MODELS:
        old = (
            pd.read_csv(ROOT / model / "test" / "predictions.csv")
            .query("method=='B1'")
            .set_index(["id", "condition"])
        )
        for r in d[d.group == "factual"].itertuples():
            for order in ORDERS:
                for setting in ["assisted", "blind"]:
                    choice = (
                        old.loc[(r.id, r.condition), order]
                        if setting == "assisted"
                        else new[model, r.id, r.condition, "standard_" + order][
                            "decision"
                        ]
                    )
                    rows.append(
                        dict(
                            id=r.id,
                            model=model,
                            order=order,
                            setting=setting,
                            condition=r.condition,
                            primary=r.primary,
                            decision=choice,
                            expected=r.expected,
                            hit=int(choice == r.expected),
                            tie=int(choice == "T"),
                        )
                    )
    p = pd.DataFrame(rows)
    assert len(p) == 1920
    p.to_csv(OUT / "factual_decisions.csv", index=False)
    p["flip"] = (
        p.groupby(["setting", "model", "id", "condition"]).decision.transform("nunique")
        > 1
    )
    p.groupby(["setting", "model", "condition"])[["hit", "tie", "flip"]].mean().to_csv(
        OUT / "factorial.csv"
    )
    w = p.pivot(
        index=["setting", "model", "id", "order"], columns="condition", values="hit"
    )
    choices = p.pivot(
        index=["setting", "model", "id", "order"],
        columns="condition",
        values="decision",
    )
    contrasts = []
    for left, right in [
        ("SS", "SV"),
        ("SS", "VS"),
        ("SV", "VV"),
        ("VS", "VV"),
        ("SV", "VS"),
    ]:
        sub = w.assign(switch=choices[left] != choices[right], delta=w[right] - w[left])
        for setting, g in sub.groupby("setting"):
            for m, s in [("All", g), *g.groupby("model")]:
                contrasts.append(
                    dict(
                        setting=setting,
                        model=m,
                        transition=left + "-" + right,
                        orders=len(s),
                        changes=int(s.switch.sum()),
                        gains=int((s.delta > 0).sum()),
                        losses=int((s.delta < 0).sum()),
                        **interval(s.groupby("id").delta.mean())
                    )
                )
    pd.DataFrame(contrasts).to_csv(OUT / "edits.csv", index=False)
    return w.loc["blind"]


def infer(wide, f):
    results = []
    leave = []
    values = []
    for name, delta in [
        ("Checklist minus plain", wide.B3 - wide.Plain),
        ("Instruction minus neutral", wide.Fresh - wide.Neutral),
        ("VS minus SV", f.VS - f.SV),
    ]:
        matched = delta.groupby(["id", "model"]).mean().unstack()
        assert not matched.isna().any().any() and matched.shape[1] == 4
        x = matched.mean(axis=1)
        values.append(matched.assign(contrast=name, mean_change=x))
        results.append(
            dict(
                contrast=name,
                n=len(x),
                nonzero=int(x.ne(0).sum()),
                **interval(x),
                p=sign_flip(x)
            )
        )
        for model in MODELS:
            leave.append(
                dict(
                    contrast=name,
                    excluded=model,
                    estimate=matched.drop(columns=model).mean(axis=1).mean(),
                )
            )
    tests = pd.DataFrame(results).sort_values("p")
    tests["holm"] = (tests.p * [3, 2, 1]).cummax().clip(upper=1)
    tests.to_csv(OUT / "tests.csv", index=False)
    pd.DataFrame(leave).to_csv(OUT / "leave_one_out.csv", index=False)
    pd.concat(values).to_csv(OUT / "question_deltas.csv")
    return tests


def run():
    new = validate_new()
    data, v = frozen()
    d = data.query("split=='test'")
    print(infer(protocols(new, d, v), expansions(new, d)).to_string(index=False))


if __name__ == "__main__":
    run()
