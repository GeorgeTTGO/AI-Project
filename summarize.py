"""Audit completed runs and summarize paired results."""

import json
from pathlib import Path
import pandas as pd
from batch import MODELS, frozen
from run import interval

PRICES = dict(
    zip(MODELS, [(0.32, 1.60), (0.255, 1.02), (0.0572, 0.1929), (0.572, 2.86)])
)


def audit(split):
    data, votes = frozen()
    design = data[data.split == split]
    rows, usage = [], []
    for model in MODELS:
        folder = Path("results") / model / split
        p = pd.read_csv(folder / "predictions.csv")
        r = pd.read_csv(folder / "requests.csv")
        meta = json.loads((folder / "run.json").read_text())
        assert meta["model"]["model"] == model
        assert r.key.is_unique and len(r) == meta["unique_requests"]
        assert set(r.key) == set(" ".join(p["keys"]).split())
        assert p[["ab", "ba"]].isin(["A", "B", "T"]).all().all()
        assert not p.duplicated(["id", "condition", "method"]).any()
        assert len(p) == len(design) * 4
        low, high = PRICES[model]
        total = r.tokens.sum(min_count=len(r))
        usage.append(
            dict(
                model=model,
                returned=", ".join(r.model.dropna().unique()),
                requests=len(r),
                attempts=meta["new_attempts"],
                tokens=total,
                est_min=total * low / 1e6,
                est_max=total * high / 1e6,
            )
        )
        for method, g in p.groupby("method"):
            assert set(zip(g.id, g.condition)) == set(zip(design.id, design.condition))
            main = g[g.primary].set_index("id")
            assert set(main.index) == set(votes[votes.split == split].index)
            truth = votes.loc[main.index, "human"]
            scores = sum(main[o].eq(truth).astype(float) for o in ["ab", "ba"]) / 2
            if method == "B1":
                base = scores
            by_version = g.pivot(index="id", columns="condition", values=["ab", "ba"])
            changes = (
                sum(
                    by_version[o, "SS"].ne(by_version[o, "SV"]).astype(float)
                    for o in ["ab", "ba"]
                )
                / 2
            )
            rows.append(
                dict(
                    model=model,
                    method=method,
                    agreement=scores.mean(),
                    flip=main.ab.ne(main.ba).mean(),
                    change=changes.mean(),
                    tie=main[["ab", "ba"]].eq("T").values.mean(),
                    calls=main.calls.mean(),
                    tokens=main.tokens.mean(),
                    **(
                        dict(zip(["delta", "lower", "upper"], interval(scores - base)))
                        if method in ("B2", "B3")
                        else {}
                    ),
                )
            )
    summary = pd.DataFrame(rows)
    costs = pd.DataFrame(usage)
    summary.to_csv(f"results/{split}-summary.csv", index=False)
    costs.to_csv(f"results/{split}-usage.csv", index=False)
    print(summary.round(4).to_string(index=False))
    print(costs.to_string(index=False))
    return summary, costs


if __name__ == "__main__":
    for split in ["dev", "test"]:
        if Path(f"results/{split}.csv").exists():
            audit(split)
