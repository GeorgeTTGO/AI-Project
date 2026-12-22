"""Offline analyses. No network calls or private workbook required."""

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
from audit import passes
from batch import MODELS, frozen
from diagnostics import PROBES, payload
from experiment import Judge, evaluate, validate
from reviewed_baselines import scores
from run import interval
from summarize import PRICES, audit

OUT = Path("results")
LABELS = dict(zip(MODELS, ["GPT", "DeepSeek", "Qwen", "Claude"]))


def check_replay(model, data):
    """Rebuild every decision from structured responses using a cache-only judge."""
    folder = OUT / model / "test"
    inputs = pd.read_csv(folder / "outputs.csv", dtype={"winner": str}).set_index("key")
    usage = pd.read_csv(folder / "requests.csv").set_index("key")
    cfg = json.loads((folder / "run.json").read_text())["model"]
    assert inputs.index.is_unique and set(inputs.index) == set(usage.index)
    records = {}
    for k, row in inputs.iterrows():
        obj = row.drop(labels=["prompt", "completion"]).dropna().to_dict()
        if "score" in obj:
            assert int(obj["score"]) == obj["score"]
            obj["score"] = int(obj["score"])
        mode = "single" if "score" in obj else ("check" if "fact1" in obj else "pair")
        records[k] = dict(
            key=k, tokens=int(usage.loc[k, "tokens"]), output=validate(obj, mode)
        )
    with TemporaryDirectory() as root:
        # 零请求上限，缺少任一缓存就报错
        judge = Judge(None, Path(root), 0)
        judge.cfg = cfg
        for k, obj in records.items():
            (judge.cache / (k + ".json")).write_text(json.dumps(obj))
        replay = pd.DataFrame(evaluate(data, judge))
    cols = ["id", "condition", "method"]
    observed = pd.read_csv(folder / "predictions.csv")
    pd.testing.assert_frame_equal(
        replay.set_index(cols).sort_index(),
        observed.set_index(cols).sort_index(),
        check_dtype=False,
    )
    return inputs


def reference_controls(d, votes):
    rows = []
    for r in d.itertuples():
        a, b = scores(r, r.a), scores(r, r.b)
        truth = votes.loc[r.id, "human"] if r.primary else r.expected
        for name in a:
            choice = "A" if a[name] > b[name] else "B" if b[name] > a[name] else "T"
            rows.append(
                dict(
                    id=r.id,
                    split=r.split,
                    condition=r.condition,
                    primary=r.primary,
                    method=name,
                    hit=choice == truth,
                    tie=choice == "T",
                )
            )
    controls = pd.DataFrame(rows)
    controls.to_csv(OUT / "rule_predictions.csv", index=False)
    controls[controls.primary].groupby(["split", "method"]).agg(
        n=("hit", "size"), hits=("hit", "sum"), ties=("tie", "sum")
    ).to_csv(OUT / "rules.csv")
    # 检查扩写后是否仍符合可自动判定的约束
    rows = []
    for r in d.itertuples():
        win, lose = (r.a, r.b) if r.expected == "A" else (r.b, r.a)
        rows.append(
            dict(
                id=r.id,
                split=r.split,
                condition=r.condition,
                group=r.group,
                winner_words=len(win.split()),
                distractor_words=len(lose.split()),
                exact_win=win == r.reference,
                contains_win=r.reference.lower() in win.lower(),
                contains_lose=r.reference.lower() in lose.lower(),
                compliant_win=passes(r, win),
                compliant_lose=passes(r, lose),
            )
        )
    checks = pd.DataFrame(rows)
    checks.to_csv(OUT / "stimuli.csv", index=False)


def paired(frame, left, right):
    w = frame.pivot(index="id", columns="condition", values=["ab", "ba"])
    return sum(w[o, left].ne(w[o, right]).astype(float) for o in ("ab", "ba")) / 2


def evaluate_probes(model, data, votes, p, group):
    assert len(group) == 240 and group.status.eq("ok").all()
    probes = group.pivot(index="id", columns="probe", values="decision")
    assert (
        set(probes.columns) == set(PROBES) and probes.isin(["A", "B", "T"]).all().all()
    )
    main = p.query("primary and method=='B1'").set_index("id").sort_index()
    assert probes.index.equals(main.index)
    for row in data[data.primary].itertuples():
        for probe in PROBES:
            args = payload(model, row, probe)
            digest = hashlib.sha256(
                json.dumps(args, sort_keys=True).encode()
            ).hexdigest()
            assert (
                digest
                == group[(group.id == row.id) & (group.probe == probe)].digest.item()
            )
    truth = votes.loc[main.index, "human"]
    probes["hit"] = (
        probes.blind_ab.eq(truth).astype(float) + probes.blind_ba.eq(truth)
    ) / 2
    probes["with_ref"] = (main.ab.eq(truth).astype(float) + main.ba.eq(truth)) / 2
    probes["gap"] = probes.with_ref - probes.hit
    probes["flip"] = probes.blind_ab.ne(probes.blind_ba)
    probes["same_order_change"] = probes.repeat.ne(main.ab)
    probes["identical_tie"] = probes.identical.eq("T")
    probes["group"] = votes.loc[main.index, "group"]
    probes["model"] = model
    return probes.reset_index()


def build():
    d, v = frozen()
    reference_controls(d, v)
    test = d.query("split=='test'")
    probes = pd.read_csv(OUT / "probes.csv") if (OUT / "probes.csv").exists() else None
    effects, events, billing, diag, changes = [], [], [], [], []
    for model in MODELS:
        folder = OUT / model / "test"
        inputs = check_replay(model, test)
        p = pd.read_csv(folder / "predictions.csv").join(v.expected, on="id")
        p["hits"] = p.ab.eq(p.expected).astype(int) + p.ba.eq(p.expected).astype(int)
        p["ties"] = p.ab.eq("T").astype(int) + p.ba.eq("T").astype(int)
        p["flipped"] = p.ab.ne(p.ba)
        p["usd_est"] = 0.0
        low, high = PRICES[model]
        usd = (inputs.prompt * low + inputs.completion * high) / 1e6
        assert usd.notna().all()
        for idx, r in p.iterrows():
            # B2/B3 的两个初始方向共用一对原始判断
            keys = r["keys"].split()
            weights = {
                "B0": [1, 1],
                "B1": [0.5, 0.5],
                "B2": [1, 1],
                "B3": [1, 1, 0.5, 0.5] if len(keys) == 4 else [1, 1],
            }[r.method]
            assert len(keys) == len(weights)
            p.at[idx, "usd_est"] = sum(usd[k] * w for k, w in zip(keys, weights))
        billing.append(
            dict(
                model=model,
                n=len(inputs),
                prompt=inputs.prompt.sum(),
                completion=inputs.completion.sum(),
                est_usd=usd.sum(),
            )
        )
        if probes is not None:
            group = probes[probes.model == model]
            diag.append(evaluate_probes(model, test, v, p, group))
        for method, g in p.groupby("method"):
            for scope, subset in [
                ("primary", g[g.primary]),
                ("all", g),
                ("factorial", g[g.group.isin(["factual", "contains_keyword"])]),
                *g.groupby("condition"),
            ]:
                effects.append(
                    dict(
                        model=model,
                        method=method,
                        scope=scope,
                        n=len(subset),
                        agreement=subset.hits.mean() / 2,
                        flip=subset.flipped.mean(),
                        tie=subset.ties.mean() / 2,
                        calls=subset.calls.mean(),
                        tokens=subset.tokens.mean(),
                        usd_est=subset.usd_est.mean(),
                        first_only=((subset.ab == "A") & (subset.ba == "B")).sum(),
                        second_only=((subset.ab == "B") & (subset.ba == "A")).sum(),
                    )
                )
            for scope, sub in [
                ("all", g),
                ("factorial", g[g.group.isin(["factual", "contains_keyword"])]),
                *g.groupby("group"),
            ]:
                for left, right in [
                    ("SS", "SV"),
                    ("SS", "VS"),
                    ("SV", "VV"),
                    ("VS", "VV"),
                ]:
                    if not {left, right}.issubset(sub.condition.unique()):
                        continue
                    x = paired(sub, left, right)
                    est, lo, hi = interval(x)
                    changes.append(
                        dict(
                            model=model,
                            method=method,
                            scope=scope,
                            transition=left + "-" + right,
                            n=len(x),
                            changed_questions=x.gt(0).sum(),
                            changed_orders=int(2 * x.sum()),
                            estimate=est,
                            low=lo,
                            high=hi,
                        )
                    )
        for (qid, cond), sub in p.groupby(["id", "condition"]):
            b = sub.set_index("method")
            if not b.loc["B1", "flipped"]:
                assert b.loc["B3", "hits"] == b.loc["B1", "hits"]
                continue
            event = dict(
                model=model,
                id=qid,
                review_id=v.loc[qid, "review_id"],
                condition=cond,
                primary=b.loc["B1", "primary"],
                expected=v.loc[qid, "expected"],
            )
            for method in ["B1", "B2", "B3"]:
                event[method] = b.loc[method, "ab"] + "/" + b.loc[method, "ba"]
            diff = int(b.loc["B3", "hits"] - b.loc["B1", "hits"])
            events.append(dict(event, net_correct_orders=diff))
    pd.DataFrame(effects).to_csv(OUT / "protocols.csv", index=False)
    pd.DataFrame(
        events,
        columns=[
            "model",
            "id",
            "review_id",
            "condition",
            "primary",
            "expected",
            "B1",
            "B2",
            "B3",
            "net_correct_orders",
        ],
    ).to_csv(OUT / "conflicts.csv", index=False)
    pd.DataFrame(billing).to_csv(OUT / "price_estimates.csv", index=False)
    pd.DataFrame(changes).to_csv(OUT / "length_changes.csv", index=False)
    if diag:
        z = pd.concat(diag)
        z.to_csv(OUT / "probe_pairs.csv", index=False)
        summaries = []
        for model, sub in z.groupby("model"):
            for scope, piece in [("all", sub), *sub.groupby("group")]:
                gap, lo, hi = interval(piece.gap)
                summaries.append(
                    dict(
                        model=model,
                        scope=scope,
                        n=len(piece),
                        reference_gap=gap,
                        low=lo,
                        high=hi,
                        **piece[
                            ["hit", "flip", "same_order_change", "identical_tie"]
                        ].mean()
                    )
                )
        pd.DataFrame(summaries).to_csv(OUT / "diagnostics.csv", index=False)


if __name__ == "__main__":
    audit("dev")
    audit("test")
    build()
