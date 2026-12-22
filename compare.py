"""Build a side-by-side table only for runs sharing the same design and labels."""

import argparse
import json
from pathlib import Path
import pandas as pd
from run import STYLE, table


def compare(paths):
    frames = []
    for folder in paths:
        meta = json.loads((folder / "run.json").read_text())
        signature = (
            meta["sha256"],
            (folder / "manifest.csv").read_bytes(),
            meta["labels"],
            meta["model"] == "mock-v1",
        )
        if frames and signature != baseline:
            raise ValueError("Incompatible data, code, labels, or mock/live modes")
        baseline = signature
        df = pd.read_csv(folder / "metrics.csv")
        df = df[df.scope == "main"].copy()
        df.insert(0, "model", folder.parent.name)
        frames.append(df)
    return pd.concat(frames).sort_values(["split", "target", "method", "model"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folders", nargs="+", type=Path)
    args = parser.parse_args()
    result = compare(args.folders)
    Path("runs").mkdir(exist_ok=True)
    result.to_csv("runs/comparison.csv", index=False)
    Path("runs/comparison.html").write_text(
        f'<!doctype html><meta charset="utf-8"><style>{STYLE}</style><h1>协议与模型 · 主样本</h1>'
        + table(result.to_dict("records"))
    )
