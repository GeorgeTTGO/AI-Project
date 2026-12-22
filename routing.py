"""Offline counterfactual replay of uniform, budgeted multi-judge routes."""

from itertools import permutations
import pandas as pd
from batch import MODELS
from followup import OUT, RAW, interval, price

ROUTES = ("Direct", "SwapPeer", "PeerSame", "PeerSwap")


def route(method, i, j, k, order):
    other = "ab" if order == "ba" else "ba"
    yield i, order
    if method != "Direct":
        yield (i if method == "SwapPeer" else j), (
            order if method == "PeerSame" else other
        )
        yield (j if method == "SwapPeer" else k), order


def simulate(calls):
    records = []
    for i, j, k in permutations(MODELS, 3):
        for order in ["ab", "ba"]:
            initial = calls[i, order]
            for method in ROUTES:
                used = []
                for key in route(method, i, j, k, order):
                    used.append(calls[key])
                    if len(used) == 2 and used[0]["pred"] == used[1]["pred"]:
                        break
                records.append(
                    dict(
                        lead=i,
                        second=j,
                        third=k,
                        order=order,
                        method=method,
                        start=initial["pred"],
                        pred=used[-1]["pred"],
                        calls=len(used),
                        tokens=sum(x["tokens"] for x in used),
                        usd=sum(x["usd"] for x in used),
                    )
                )
    return records


def replay(source):
    # 路由完成后才连接标签
    keys = ["round", "id", "condition"]
    rows = []
    for key, g in source.groupby(keys):
        calls = g.set_index(["model", "order"])[["pred", "tokens", "usd"]].to_dict(
            "index"
        )
        assert len(calls) == 8 and g.target.nunique() == 1
        decisions = simulate(calls)
        for d in decisions:
            d.update(dict(zip(keys, key)), target=g.target.iloc[0])
        rows.extend(decisions)
    p = pd.DataFrame(rows)
    p["hit"] = p.pred == p.target
    p["tie"] = p.pred == "T"
    p["base"] = p.start == p.target
    p["fixed"] = ~p.base & p.hit
    p["harmed"] = p.base & ~p.hit
    p["missed"] = ~p.base & (p.calls == 2)
    p["flip"] = (
        p.groupby(keys + ["lead", "second", "third", "method"]).pred.transform(
            "nunique"
        )
        > 1
    )
    return p


def summarize(p, name):
    rows = []
    by = ["round", "method"]
    unit = ["round", "id", "method"]
    cols = [
        "hit",
        "tie",
        "flip",
        "calls",
        "tokens",
        "usd",
        "base",
        "fixed",
        "harmed",
        "missed",
    ]
    q = p.groupby(unit)[cols].mean()
    q.to_csv(OUT / (name + "_questions.csv"))
    for (rnd, method), g in q.groupby(by):
        rows.append(
            dict(
                round=rnd,
                method=method,
                **g.mean().to_dict(),
                **interval(g.hit - g.base)
            )
        )
    pd.DataFrame(rows).to_csv(OUT / (name + ".csv"), index=False)
    return q


def run():
    j = pd.read_csv(OUT / "paired_decisions.csv")
    source = j[j.method.isin(["B1", "Fresh"])].rename(
        columns={"method": "round", "human": "target"}
    )
    human = replay(source.assign(condition="main"))
    q = summarize(human, "routes")
    assert len(q) == 60 * 4 * 2
    human.groupby(["round", "method", "lead"])[
        ["hit", "base", "calls", "flip"]
    ].mean().to_csv(OUT / "route_leads.csv")
    # 单列有相同触发条件的三种第三票策略
    ref = (
        j[j.method.isin(["Plain", "B3"])]
        .groupby(["method", "id"])
        .hit.mean()
        .unstack("method")
    )
    swap = q.loc["B1"].xs("SwapPeer", level="method")
    comparisons = []
    for method in ["Plain", "B3"]:
        comparisons.append(
            dict(
                contrast="SwapPeer-" + method,
                stage="B1",
                **interval(swap.hit - ref[method])
            )
        )
    for rnd in ["B1", "Fresh"]:
        z = q.loc[rnd].hit.unstack("method")
        for method in ["PeerSame", "SwapPeer"]:
            comparisons.append(
                dict(
                    contrast="PeerSwap-" + method,
                    stage=rnd,
                    **interval(z.PeerSwap - z[method])
                )
            )
    pd.DataFrame(comparisons).to_csv(OUT / "route_differences.csv", index=False)

    factual = (
        pd.read_csv(OUT / "factual_decisions.csv")
        .query("setting=='blind'")
        .rename(columns={"decision": "pred", "expected": "target"})
    )
    costs = pd.read_csv(RAW)
    costs = costs[costs.probe.str.startswith("standard")].copy()
    costs["order"] = costs.probe.str[-2:]
    costs["usd"] = costs.apply(price, axis=1)
    factual = factual.merge(
        costs[["model", "id", "condition", "order", "usd", "tokens"]],
        on=["model", "id", "condition", "order"],
        validate="1:1",
    )
    assert len(factual) == 960
    variants = replay(factual.assign(round="Fresh"))
    summarize(variants, "routes_factual")
    w = variants.pivot(
        index=["id", "lead", "second", "third", "order", "method"],
        columns="condition",
        values="pred",
    )
    change = []
    for right in ["SV", "VS"]:
        changed = w.SS.ne(w[right]).groupby(["id", "method"]).mean().unstack()
        for method in ROUTES:
            change.append(
                dict(
                    method=method,
                    transition="SS-" + right,
                    rate=changed[method].mean(),
                    **interval(changed[method] - changed.Direct)
                )
            )
    pd.DataFrame(change).to_csv(OUT / "route_changes.csv", index=False)


if __name__ == "__main__":
    run()
