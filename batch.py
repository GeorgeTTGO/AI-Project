"""Run a frozen split with independent question workers."""
import sys
import json
import httpx
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pandas as pd
import formal
from experiment import Judge, design, evaluate
from compare import compare

MODELS = ["gpt-6.2-sol", "deepseek-flash-1017", "qwen3.8-flash", "claude-sonnet-5-5"]


def frozen():
    votes = pd.read_csv("reviewed.csv", index_col="id")
    raw = design()
    rows = []
    for item in votes.itertuples():
        d = raw[raw.id == item.Index].copy()
        for col in ["a", "b", "reference"]:
            if item.review_id == "Test-28":
                d[col] = d[col].str.replace(r"11\.70 m/(?!s)", "11.70 m/s", regex=True)
            d[col] = d[col].map(formal.clean)
        if item.expected == "B":
            d[["a", "b"]] = d[["b", "a"]].to_numpy()
        rows.append(d.assign(split=item.split, review_id=item.review_id,
                             primary=d.condition.eq(item.condition), expected=item.expected))
    return pd.concat(rows, ignore_index=True), votes


def parallel(df, judge):
    # 同一题的变体共用缓存，不同题并发执行
    groups = list(df.groupby("id", sort=False))
    def work(group):
        local = Judge(judge.cfg, judge.cache.parent, judge.limit // len(groups))
        if local.cfg:
            post = local.client.post
            def send(url, *, json):
                body = dict(json)
                if body["model"].startswith("deepseek"):
                    body["thinking"] = {"type": "disabled"}
                response = post(url, json=body)
                if response.is_success:
                    choice = response.json()["choices"][0]
                    if choice.get("finish_reason") == "length":
                        raise RuntimeError("Truncated")
                return response
            local.client.post = send
        try:
            return list(evaluate(group[1], local)), local.calls
        finally:
            if local.cfg:
                local.client.close()
    with ThreadPoolExecutor(3) as pool:
        for rows, calls in pool.map(work, groups):
            judge.calls += calls
            yield from rows


if __name__ == "__main__":
    split = sys.argv[1]
    assert split in ("dev", "test")
    paths = []
    errors = {}
    Path("results").mkdir(exist_ok=True)
    for model in MODELS:
        folder = Path("results") / model / split
        if not folder.exists():
            try:
                formal.run("mock", split, 600 if split == "dev" else 1800,
                           teamo_model=model, frozen=True)
            except Exception as exc:
                detail = type(exc).__name__
                if isinstance(exc, httpx.HTTPStatusError):
                    detail += str(exc.response.status_code)
                elif str(exc) in ("Truncated", "Invalid judge output after retries"):
                    detail = str(exc)
                errors[model] = detail
                continue
            source = next(Path("formal_results").glob(f"teamo-{model}-*/{split}"))
            folder.parent.mkdir(parents=True, exist_ok=True)
            source.rename(folder)
        paths.append(folder)
    if errors:
        Path("results/errors.json").write_text(json.dumps(errors))
        sys.exit(1)
    Path("results/errors.json").unlink(missing_ok=True)
    compare(paths).to_csv(f"results/{split}.csv", index=False)
