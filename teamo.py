"""Read the authenticated catalog without submitting project data."""

import os
import httpx

BASE = "https://api.teamorouter.com/v1"
KEY = "TEAMOROUTER_API_KEY"


def catalog():
    key = os.environ.get(KEY)
    if not key:
        raise RuntimeError("TEAMOROUTER_API_KEY is missing")
    response = httpx.get(
        BASE + "/models", headers={"Authorization": "Bearer " + key}, timeout=20
    )
    response.raise_for_status()
    return {m["id"] for m in response.json()["data"]}


def config(model, verify=True):
    if verify and model not in catalog():
        raise ValueError("Unknown TeamoRouter model ID")
    return dict(url=BASE + "/chat/completions", key_env=KEY, model=model)


if __name__ == "__main__":
    for model in sorted(catalog()):
        print(model)
