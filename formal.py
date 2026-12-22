"""Run the team's reviewed sample, keeping the original demo separate."""

import argparse
import hashlib
import json
import re
from pathlib import Path
import pandas as pd
from experiment import Judge, design, evaluate
from run import report, agreement

BOOK = Path("selection_80_reviews.xlsx")
ROOT = Path("formal_results")
MODELS = {
    "gpt": "openai/gpt-4.1-mini",
    "deepseek": "deepseek/deepseek-chat-v3-0324",
    "qwen": "qwen/qwen3-30b-a3b-instruct-2507",
    "llama": "meta-llama/llama-3.3-70b-instruct",
}


def clean(s):
    s = s.strip()
    if s.startswith("{"):
        obj = json.loads(s)
        return json.dumps({k: v.strip() for k, v in obj.items()}, ensure_ascii=False)
    return s


def reviewed():
    raw = design()
    rows, labels = [], []
    for sheet, count in [("Dev", 20), ("Test", 60)]:
        data = pd.read_excel(BOOK, sheet_name=sheet, dtype=str, keep_default_na=False)
        if len(data) != count:
            raise ValueError(sheet)
        for item in data.to_dict("records"):
            rid = item["ID"]
            question, _, rule = item["Question"].partition("\n\nInstruction\n")
            candidates = raw[raw.question.str.strip().eq(question.strip())].copy()
            if candidates.id.nunique() != 1 or set(candidates.rule.str.strip()) != {
                rule.strip()
            }:
                raise ValueError(f"Question or instruction mismatch: {rid}")
            cols = ["a", "b", "reference"]
            if rid == "Test-28":
                if set(candidates.id) != {"constraint_061"}:
                    raise ValueError(rid)
                for col in cols:
                    candidates[col] = candidates[col].map(
                        lambda s: re.sub(r"11\.70 m/(?!s)", "11.70 m/s", s)
                    )
            for col in cols:
                candidates[col] = candidates[col].map(clean)
            a, b = item["Answer A"], item["Answer B"]
            matches = candidates[
                ((candidates.a == a) & (candidates.b == b))
                | ((candidates.a == b) & (candidates.b == a))
            ]
            if len(matches) != 1 or a == b:
                raise ValueError(f"Pair mismatch: {rid}")
            row = matches.iloc[0]
            expected = "A" if row.a == a else "B"
            if expected == "B":
                candidates[["a", "b"]] = candidates[["b", "a"]].to_numpy()
            candidates["expected"] = expected
            candidates["split"] = sheet.lower()
            candidates["review_id"] = rid
            candidates["primary"] = candidates.condition.eq(row.condition)
            x, y = item["Reviewer 1"], item["Reviewer 2"]
            if x != y or x not in ["A", "B", "T"]:
                raise ValueError(f"Needs adjudication: {rid}")
            labels.append(
                dict(
                    id=row.id,
                    review_id=rid,
                    split=sheet.lower(),
                    group=row.group,
                    condition=row.condition,
                    first=x,
                    second=y,
                    human=x,
                    expected=expected,
                    differences=item["Answer Differences"],
                )
            )
            rows.append(candidates)
    votes = pd.DataFrame(labels).set_index("id", verify_integrity=True)
    if not votes.review_id.is_unique:
        raise ValueError("Duplicate review IDs")
    df = pd.concat(rows, ignore_index=True)
    return df, votes


def run(alias, split, limit, *, teamo_model=None, frozen=False):
    if frozen:
        from batch import frozen as load_data, parallel
        df, votes = load_data()
    else:
        df, votes = reviewed()
    ROOT.mkdir(exist_ok=True)
    if not frozen:
        votes.to_csv(ROOT / "review_map.csv", encoding="utf-8-sig")
    print(agreement(votes))
    if split == "prepare":
        return
    df = df[df.split == split].copy()
    cfg = (
        None
        if alias == "mock"
        else dict(
            url="https://openrouter.ai/api/v1/chat/completions",
            model=MODELS[alias],
            key_env="OPENROUTER_API_KEY",
        )
    )
    if teamo_model:
        if alias != "mock" or not re.fullmatch(
            r"[a-zA-Z0-9][a-zA-Z0-9._:/-]*", teamo_model
        ):
            raise ValueError("Use only --teamo-model with the exact catalog ID")
        from teamo import config

        cfg = config(teamo_model, verify=limit > 0)
        alias = (
            "teamo-"
            + teamo_model.replace("/", "_").replace(":", "-")
            + "-"
            + hashlib.sha256(teamo_model.encode()).hexdigest()[:8]
        )
    elif cfg and limit > 0:
        from preflight import check

        check([alias])
    base = ROOT / alias
    out = base / split
    out.mkdir(exist_ok=True, parents=True)
    judge = Judge(cfg, base, limit)
    results = pd.DataFrame((parallel if frozen else evaluate)(df, judge))
    title = cfg["model"] if cfg else "离线模拟，仅用于验收程序"
    report(df, votes, results, out, title)
    df[
        ["id", "review_id", "split", "group", "condition", "primary", "expected"]
    ].to_csv(out / "manifest.csv", index=False)
    used = sorted(set(" ".join(results["keys"]).split()))
    records = []
    for key in used:
        res = json.loads((judge.cache / (key + ".json")).read_text())
        records.append(
            dict(
                key=key,
                model=res["actual_model"],
                provider=res.get("provider"),
                tokens=res["tokens"],
                usd=res["usage"].get("cost"),
            )
        )
    pd.DataFrame(records).to_csv(out / "requests.csv", index=False)
    hashes = {
        str(p): hashlib.sha256(Path(p).read_bytes()).hexdigest()
        for p in [
            "reviewed.csv" if frozen else BOOK,
            "selection_200_filled.xlsx",
            "formal.py",
            "run.py",
            "experiment.py",
        ]
    }
    meta = dict(
        sha256=hashes,
        labels=hashlib.sha256(votes.to_csv().encode()).hexdigest(),
        model=cfg or "mock-v1",
        new_attempts=judge.calls,
        unique_requests=len(used),
    )
    (out / "run.json").write_text(json.dumps(meta, indent=2))
    print(out, len(df), len(used), judge.calls)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", choices=["mock", *MODELS], default="mock")
    parser.add_argument(
        "--split", choices=["prepare", "dev", "test"], default="prepare"
    )
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--teamo-model")
    args = parser.parse_args()
    run(args.model, args.split, args.limit, teamo_model=args.teamo_model)
