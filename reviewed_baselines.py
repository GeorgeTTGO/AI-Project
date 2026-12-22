"""Compute reference-only controls against the two reviewers' votes."""

import json
import pandas as pd
from formal import reviewed, ROOT
from audit import passes


def scores(r, s):
    ref = r.reference
    value = json.loads(ref)["answer"] if r.group == "json_format" else ref
    return {
        "longer": len(s.split()),
        "shorter": -len(s.split()),
        "exact": s == ref,
        "contains": ref.casefold() in s.casefold(),
        "value_rules": value.casefold() in s.casefold() and passes(r, s) is not False,
    }


def controls():
    data, votes = reviewed()
    rows = []
    for r in data[data.primary].itertuples():
        a, b = scores(r, r.a), scores(r, r.b)
        for method in a:
            pred = (
                "A" if a[method] > b[method] else "B" if b[method] > a[method] else "T"
            )
            rows.append(
                dict(
                    split=r.split,
                    review_id=r.review_id,
                    method=method,
                    pred=pred,
                    hit=pred == votes.loc[r.id, "human"],
                    tie=pred == "T",
                )
            )
    results = pd.DataFrame(rows)
    summary = results.groupby(["split", "method"]).agg(
        n=("hit", "size"),
        hits=("hit", "sum"),
        agreement=("hit", "mean"),
        ties=("tie", "sum"),
    )
    ROOT.mkdir(exist_ok=True)
    results.to_csv(ROOT / "control_predictions.csv", index=False)
    summary.to_csv(ROOT / "controls.csv")
    print(summary)


if __name__ == "__main__":
    controls()
