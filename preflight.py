"""Check key cap and catalog without sending questions or generating text."""

import os
import httpx
from formal import MODELS


def check(aliases):
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        raise RuntimeError("OPENROUTER_API_KEY is not configured")
    with httpx.Client(base_url="https://openrouter.ai/api/v1/", timeout=30) as client:
        info = (
            client.get("key", headers={"Authorization": "Bearer " + key})
            .raise_for_status()
            .json()["data"]
        )
        cap = info.get("limit")
        remaining = info.get("limit_remaining")
        if cap is None or not 0 < cap <= 10 or info.get("limit_reset") or not remaining:
            raise RuntimeError(
                "Requires a funded dedicated key capped at $10 or less with no reset"
            )
        print("Remaining key limit (USD)", remaining)
        catalog = client.get("models").raise_for_status().json()["data"]
    lookup = {m["id"]: m for m in catalog}
    missing = []
    for alias in aliases:
        name = MODELS[alias]
        item = lookup.get(name)
        if not item or not {"temperature", "max_tokens"}.issubset(
            item.get("supported_parameters", [])
        ):
            missing.append(name)
            continue
        print(
            name,
            "USD per million input/output tokens",
            *[float(item["pricing"][k]) * 1e6 for k in ("prompt", "completion")],
        )
    if missing:
        raise RuntimeError(f"Check model names or support: {missing}")


if __name__ == "__main__":
    check(MODELS)
