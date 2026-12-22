"""List-price estimates, excluding failed attempts and provider-side adjustments."""

from pathlib import Path
import pandas as pd
from summarize import PRICES
from batch import MODELS


def ledger():
    root = Path("results")
    rows = []
    for model in MODELS:
        lo, hi = PRICES[model]
        for stage in ("dev", "test", "probes", "blind_checks"):
            if stage in ("dev", "test"):
                r = pd.read_csv(root / model / stage / "requests.csv")
                if stage == "test":
                    r = r.merge(
                        pd.read_csv(root / model / stage / "outputs.csv"),
                        on="key",
                        validate="one_to_one",
                    )
            else:
                if not (root / (stage + ".csv")).exists():
                    continue
                r = pd.read_csv(root / (stage + ".csv")).query(
                    "model==@model and status=='ok'"
                )
            n = int(r.tokens.sum())
            if stage == "dev":
                a, b = n * lo / 1e6, n * hi / 1e6
            else:
                assert (r.prompt + r.completion == r.tokens).all()
                a = b = (r.prompt.sum() * lo + r.completion.sum() * hi) / 1e6
            rows.append(
                dict(
                    model=model,
                    stage=stage,
                    successful=len(r),
                    tokens=n,
                    estimate_low_usd=a,
                    estimate_high_usd=b,
                )
            )
    cost = pd.DataFrame(rows)
    cost.to_csv(root / "ledger.csv", index=False)
    print(cost.groupby("stage").sum(numeric_only=True))
    print(cost.sum(numeric_only=True))


if __name__ == "__main__":
    ledger()
