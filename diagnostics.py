"""Independent controls for repeatability, ties and reference access."""

from pacing import send_paced
import hashlib
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pandas as pd
from batch import MODELS, frozen
from experiment import SYSTEM, PAIR, CHECK, validate, mapped
from teamo import BASE, KEY

PROBES = ("repeat", "identical", "blind_ab", "blind_ba")


def payload(model, row, probe):
    """Create a fresh request. Never include votes or identities."""
    assert probe in (*PROBES, "blind_check_ab", "blind_check_ba")
    answers = (row.a, row.b)
    if probe == "identical":
        answers = (row.reference, row.reference)
    elif probe.endswith("_ba"):
        answers = answers[::-1]
    data = dict(
        question=row.question,
        constraint=row.rule,
        reference=row.reference,
        candidates=answers,
    )
    system = SYSTEM
    if probe.startswith("blind"):
        data.pop("reference")
        system = system.replace(" using the trusted reference", "")
    messages = [
        dict(
            role="system",
            content=system
            + (
                CHECK.replace(
                    "against the reference and constraint",
                    "for factual correctness and constraint compliance",
                )
                if "check" in probe
                else PAIR
            ),
        ),
        dict(role="user", content=json.dumps(data, ensure_ascii=False)),
    ]
    args = dict(model=model, messages=messages, temperature=0, max_tokens=192)
    if model.startswith("deepseek"):
        args["thinking"] = {"type": "disabled"}
    return args


def request(client, job, *, make_payload=payload):
    model, row, probe = job
    body = make_payload(model, row, probe)
    result = dict(
        model=model,
        id=row.id,
        probe=probe,
        digest=hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest(),
    )
    for attempt in range(1, 5):
        result["attempts"] = attempt
        try:
            response = send_paced(client.post, BASE + "/chat/completions", json=body)
            if not response.is_success:
                result["status"] = str(response.status_code)
                if response.status_code < 500 and response.status_code != 429:
                    break
            else:
                response = response.json()
                choice = response["choices"][0]
                raw = choice["message"]["content"].strip()
                if raw.startswith("```") and raw.endswith("```"):
                    raw = raw[3:-3].removeprefix("json").strip()
                pred = validate(
                    json.loads(raw), "check" if "check" in probe else "pair"
                )
                usage = response.get("usage") or {}
                return dict(
                    result,
                    status="ok",
                    returned=response.get("model"),
                    decision=mapped({"output": pred}, probe.endswith("_ba")),
                    prompt=usage.get("prompt_tokens"),
                    completion=usage.get("completion_tokens"),
                    tokens=usage.get("total_tokens"),
                )
        except (
            ValueError,
            TypeError,
            KeyError,
            IndexError,
            AttributeError,
            httpx.TransportError,
        ) as exc:
            result["status"] = type(exc).__name__
        time.sleep(2**attempt)
    return result


def run():
    data, _ = frozen()
    items = data.query("primary and split == 'test'")
    assert len(items) == 60 and Path("results/test.csv").exists()
    path = Path("results/probes.csv")
    previous = {}
    if path.exists():
        for r in pd.read_csv(path).to_dict("records"):
            if r["status"] == "ok":
                previous[r["model"], r["id"], r["probe"]] = r
    jobs = [
        (m, row, p)
        for row in items.itertuples()
        for p in PROBES
        for m in MODELS
        if (m, row.id, p) not in previous
    ]
    with httpx.Client(
        headers={"Authorization": "Bearer " + os.environ[KEY]}, timeout=90
    ) as client:
        with ThreadPoolExecutor(12) as pool:
            for start in range(0, len(jobs), 96):
                batch = jobs[start : start + 96]
                records = list(pool.map(lambda j: request(client, j), batch))
                for r in records:
                    previous[r["model"], r["id"], r["probe"]] = r
                pd.DataFrame(previous.values()).to_csv(path, index=False)
                if sum(r["status"] != "ok" for r in records) > 6:
                    raise RuntimeError("Repeated failures. Inspect status codes.")
    assert len(previous) == 960 and all(r["status"] == "ok" for r in previous.values())


if __name__ == "__main__":
    run()
