"""Run a frozen split with independent question workers."""

from pacing import send_paced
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
        rows.append(
            d.assign(
                split=item.split,
                review_id=item.review_id,
                primary=d.condition.eq(item.condition),
                expected=item.expected,
            )
        )
    return pd.concat(rows, ignore_index=True), votes


def parallel(df, judge):
    # 同一题的变体共用缓存，不同题并发执行
    groups = list(df.groupby("id", sort=False))

    def work(group):
        local = Judge(judge.cfg, judge.cache.parent, judge.limit // len(groups))
        if local.cfg:
            # 断点只保存校验过的结构化输出和计量信息
            partial = Path("results") / "checkpoint" / local.cfg["model"]
            partial.mkdir(parents=True, exist_ok=True)
            saved = partial / (group[0] + ".json")
            if saved.exists():
                for item in json.loads(saved.read_text()):
                    (local.cache / (item["key"] + ".json")).write_text(json.dumps(item))
            ask = local.ask
            records = {}

            def remember(*args):
                result = ask(*args)
                records[result["key"]] = {
                    k: v for k, v in result.items() if k != "request"
                }
                return result

            local.ask = remember
            post = local.client.post

            def send(url, *, json):
                body = dict(json)
                if body["model"].startswith("deepseek"):
                    body["thinking"] = {"type": "disabled"}
                response = send_paced(post, url, json=body)
                if response.is_success:
                    choice = response.json()["choices"][0]
                    if choice.get("finish_reason") == "length":
                        raise httpx.ReadError("Truncated")
                return response

            local.client.post = send
        try:
            return list(evaluate(group[1], local)), local.calls
        finally:
            if local.cfg:
                if records:
                    saved.write_text(json.dumps(list(records.values())))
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

    def run_model(model):
        folder = Path("results") / model / split
        if not folder.exists():
            try:
                formal.run(
                    "mock",
                    split,
                    600 if split == "dev" else 1800,
                    teamo_model=model,
                    frozen=True,
                )
            except Exception as exc:
                detail = type(exc).__name__
                if isinstance(exc, httpx.HTTPStatusError):
                    detail += str(exc.response.status_code)
                elif str(exc) in ("Truncated", "Invalid judge output after retries"):
                    detail = str(exc)
                errors[model] = detail
                return
            source = next(Path("formal_results").glob(f"teamo-{model}-*/{split}"))
            folder.parent.mkdir(parents=True, exist_ok=True)
            source.rename(folder)
            logs = []
            for f in (source.parent / "cache").glob("*.json"):
                item = json.loads(f.read_text())
                u = item["usage"]
                logs.append(
                    dict(
                        key=item["key"],
                        prompt=u.get("prompt_tokens"),
                        completion=u.get("completion_tokens"),
                        **item["output"],
                    )
                )
            pd.DataFrame(logs).sort_values("key").to_csv(
                folder / "outputs.csv", index=False
            )
            for f in (Path("results") / "checkpoint" / model).glob("*.json"):
                f.unlink()
        return folder

    with ThreadPoolExecutor(3) as pool:
        # 分组顺序不影响题目顺序
        paths = list(pool.map(run_model, MODELS))
    if errors:
        Path("results/errors.json").write_text(json.dumps(errors))
        sys.exit(1)
    Path("results/errors.json").unlink(missing_ok=True)
    compare(paths).to_csv(f"results/{split}.csv", index=False)
