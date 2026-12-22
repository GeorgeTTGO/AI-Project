"""Exploratory reference-free aggregation, conditional on existing conflicts."""

import json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import os

import httpx
import pandas as pd
from batch import MODELS, frozen
from diagnostics import request
from run import interval
from teamo import KEY

OUT = Path("results")
CHECKS = OUT / "blind_checks.csv"


def build(call=False):
    d, v = frozen()
    data = d.query("split=='test' and primary").set_index("id", drop=False)
    probes = pd.read_csv(OUT / "probes.csv")
    assert len(probes) == 960 and probes.status.eq("ok").all()
    w = probes.pivot(index=["model", "id"], columns="probe", values="decision")
    assert w.shape == (240, 4)
    checks = (
        pd.read_csv(CHECKS) if CHECKS.exists() else pd.DataFrame(columns=probes.columns)
    )
    todo = []
    for (model, k), r in w.iterrows():
        old = checks[
            (checks.model == model)
            & (checks.id == k)
            & (checks.probe == "blind_ab")
            & (checks.status == "ok")
        ]
        if old.empty:
            todo.append((model, data.loc[k], "blind_ab"))
        if r.blind_ab == r.blind_ba:
            continue
        for probe in ("blind_check_ab", "blind_check_ba"):
            existing = checks[
                (checks.model == model)
                & (checks.id == k)
                & (checks.probe == probe)
                & (checks.status == "ok")
            ]
            if existing.empty:
                todo.append((model, data.loc[k], probe))
    if todo:
        if not call:
            raise RuntimeError(f"Missing {len(todo)} blind checks")
        with httpx.Client(
            headers={"Authorization": "Bearer " + os.environ[KEY]}, timeout=90
        ) as client:
            with ThreadPoolExecutor(10) as pool:
                rows = list(pool.map(lambda j: request(client, j), todo))
        checks = pd.DataFrame(checks[checks.status == "ok"].to_dict("records") + rows)
        checks.to_csv(CHECKS, index=False)
    assert checks.status.eq("ok").all()
    w["blind_repeat"] = (
        checks[checks.probe == "blind_ab"].set_index(["model", "id"]).decision
    )
    assert w.blind_repeat.notna().all()
    w["swapped"] = w.blind_ab.ne(w.blind_ba)
    w["repeat_change"] = w.blind_ab.ne(w.blind_repeat)
    w.to_csv(OUT / "blind_repeat.csv")
    decisions = checks.set_index(["model", "id", "probe"]).decision.to_dict()
    rec = []
    for (model, k), r in w.iterrows():
        a, b = r.blind_ab, r.blind_ba
        choice = (a, b)
        conflict = a != b
        for method in ("B1", "B2", "B3"):
            if conflict and method == "B2":
                choice = ("T", "T")
            if conflict and method == "B3":
                choice = tuple(
                    decisions[model, k, "blind_check_" + s] for s in ("ab", "ba")
                )
            rec.append(
                dict(
                    model=model,
                    id=k,
                    method=method,
                    ab=choice[0],
                    ba=choice[1],
                    agreement=choice.count(v.loc[k, "human"]) / 2,
                    flip=choice[0] != choice[1],
                    tie=choice.count("T") / 2,
                    calls=1 if method == "B1" else 2 + int(conflict and method == "B3"),
                )
            )
    pairs = pd.DataFrame(rec)
    pairs.to_csv(OUT / "blind_predictions.csv", index=False)
    stats = []
    for model in MODELS:
        part = pairs[pairs.model == model].set_index("id")
        for method, g in part.groupby("method"):
            delta, lo, hi = interval(g.agreement - part[part.method == "B1"].agreement)
            stats.append(
                dict(
                    model=model,
                    method=method,
                    delta=delta,
                    low=lo,
                    high=hi,
                    **g[["agreement", "flip", "tie", "calls"]].mean(),
                )
            )
    pd.DataFrame(stats).to_csv(OUT / "blind_summary.csv", index=False)


if __name__ == "__main__":
    import sys

    build(call="--live" in sys.argv)
