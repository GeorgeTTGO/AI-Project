"""Paired sensitivity analysis of reference-free responses."""

import hashlib
import json
from math import comb
from pathlib import Path
import pandas as pd
from batch import frozen, MODELS
from diagnostics import payload
from run import interval


def mcnemar(a, b):
    # 双侧精确检验，只使用不一致的配对
    n = a + b
    return min(1.0, 2 * sum(comb(n, k) for k in range(min(a, b) + 1)) / 2**n)


def analyze():
    root = Path("results")
    data, _ = frozen()
    items = data.query("primary and split=='test'").set_index("id", drop=False)
    w = pd.read_csv(root / "blind_repeat.csv")
    calls = pd.read_csv(root / "blind_checks.csv")
    assert len(calls) == len(w) + 2 * w.swapped.sum()
    assert len(w) == 240 and calls.status.eq("ok").all()
    assert not calls.duplicated(["model", "id", "probe"]).any()
    for c in calls.itertuples():
        args = payload(c.model, items.loc[c.id], c.probe)
        assert (
            hashlib.sha256(json.dumps(args, sort_keys=True).encode()).hexdigest()
            == c.digest
        )
    rows = []
    for m in MODELS:
        g = w[w.model == m]
        swapped = g.blind_ab != g.blind_ba
        repeat = g.blind_ab != g.blind_repeat
        a = int((swapped & ~repeat).sum())
        b = int((~swapped & repeat).sum())
        est, lo, hi = interval(swapped.astype(int) - repeat.astype(int))
        rows.append(
            dict(
                model=m,
                n=len(g),
                swap=int(swapped.sum()),
                repeat=int(repeat.sum()),
                swap_only=a,
                repeat_only=b,
                estimate=est,
                low=lo,
                high=hi,
                p=mcnemar(a, b),
                first=int(((g.blind_ab == "A") & (g.blind_ba == "B")).sum()),
                second=int(((g.blind_ab == "B") & (g.blind_ba == "A")).sum()),
            )
        )
    df = pd.DataFrame(rows).sort_values("p")
    # 四个模型的多重比较校正
    df["holm"] = (df.p * list(range(len(df), 0, -1))).cummax().clip(upper=1)
    df.to_csv(root / "sensitivity.csv", index=False)
    print(df.to_string(index=False))


if __name__ == "__main__":
    analyze()


def effects():
    root = Path("results")
    p = pd.read_csv(root / "blind_predictions.csv")
    x = p.pivot(index=["id", "model"], columns="method", values="agreement")
    rows = []
    for model, g in x.groupby("model"):
        change = g.B3 - g.B1
        win, loss = int((change > 0).sum()), int((change < 0).sum())
        rows.append(
            dict(
                model=model,
                win=win,
                loss=loss,
                unchanged=len(g) - win - loss,
                delta=change.mean(),
                sign_p=mcnemar(win, loss),
            )
        )
    df = pd.DataFrame(rows).sort_values("sign_p")
    df["holm"] = (df.sign_p * list(range(len(df), 0, -1))).cummax().clip(upper=1)
    df.to_csv(root / "blind_effects.csv", index=False)


if __name__ == "__main__":
    effects()
