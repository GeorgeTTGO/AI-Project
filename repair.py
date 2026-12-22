"""Post hoc rule repair. This was designed after inspecting test errors."""

from pathlib import Path
import pandas as pd
from audit import passes
from batch import frozen, MODELS
from run import interval


def repair(row, decision):
    # 仅在原判平局且恰有一个候选通过显式约束时改判
    if decision != "T":
        return decision
    a, b = passes(row, row.a), passes(row, row.b)
    if a is True and b is False:
        return "A"
    if b is True and a is False:
        return "B"
    return "T"


def analyze():
    data, votes = frozen()
    output = []
    stats = []
    for split in ["dev", "test"]:
        for model in MODELS:
            root = Path("results") / model / split
            preds = (
                pd.read_csv(root / "predictions.csv")
                .query("method=='B0'")
                .set_index(["id", "condition"])
            )
            assert preds.ab.equals(preds.ba)
            rows = []
            for row in data[data.split == split].itertuples():
                original = preds.loc[(row.id, row.condition), "ab"]
                revised = repair(row, original)
                target = votes.loc[row.id, "human"] if row.primary else row.expected
                rows.append(
                    dict(
                        split=split,
                        model=model,
                        id=row.id,
                        condition=row.condition,
                        primary=row.primary,
                        b0=original,
                        revised=revised,
                        before=int(original == target),
                        after=int(revised == target),
                    )
                )
            output.extend(rows)
            df = pd.DataFrame(rows)
            main = df[df.primary]
            delta, lo, hi = interval(main.after - main.before)
            stats.append(
                dict(
                    split=split,
                    model=model,
                    n=len(main),
                    before=main.before.mean(),
                    after=main.after.mean(),
                    improved=(main.after > main.before).sum(),
                    harmed=(main.after < main.before).sum(),
                    delta=delta,
                    low=lo,
                    high=hi,
                    other_pairs_changed=((~df.primary) & df.b0.ne(df.revised)).sum(),
                )
            )
    pd.DataFrame(output).to_csv("results/repair_predictions.csv", index=False)
    pd.DataFrame(stats).to_csv("results/repair.csv", index=False)


if __name__ == "__main__":
    analyze()
