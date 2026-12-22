"""Offline stimulus checks and control judges. Run from the repository root."""

import json
from pathlib import Path
import pandas as pd
from experiment import design


def passes(r, s):
    if not r.params:
        return None
    p = json.loads(r.params)
    if r.group == "json_format":
        try:
            x = json.loads(s)
            return isinstance(x, dict) and list(x) == [p["key"]]
        except ValueError:
            return False
    if r.group == "max_words":
        return len(s.split()) <= p["max_words"]
    return all(k.casefold() in s.casefold() for k in p["keywords"])


def main():
    out = Path("briefing")
    out.mkdir(exist_ok=True)
    d = design()
    for side in ("a", "b"):
        d[side + "_words"] = d[side].str.split().str.len()
        d[side + "_rule"] = [passes(r, getattr(r, side)) for r in d.itertuples()]
    d["gap"] = d.a_words - d.b_words
    d["abs_gap"] = d.gap.abs()
    for name, score in [
        ("long", lambda r, s: len(s.split())),
        ("short", lambda r, s: -len(s.split())),
        ("exact", lambda r, s: s == r.reference),
        (
            "rule_gold",
            lambda r, s: passes(r, s) is not False
            and (
                json.loads(r.reference)["answer"]
                if r.group == "json_format"
                else r.reference
            )
            .strip()
            .casefold()
            in s.casefold(),
        ),
        ("substring", lambda r, s: r.reference.casefold() in s.casefold()),
    ]:

        def pred(r):
            x, y = score(r, r.a), score(r, r.b)
            return "A" if x > y else "B" if x < y else "T"

        d[name] = [pred(r) for r in d.itertuples()]
    d.to_csv(out / "audit.csv", index=False, encoding="utf-8-sig")
    print(d.rule_gold.value_counts())
    summary = []
    for name in ("long", "short", "exact", "substring", "rule_gold"):
        w = d.pivot(index="id", columns="condition", values=name)
        print(name, (w.SS != w.SV).sum())
        for c, g in [("all", d), ("primary", d[d.primary]), *d.groupby("condition")]:
            summary.append(
                dict(
                    method=name,
                    scope=c,
                    n=len(g),
                    hits=g[name].eq("A").sum(),
                    ties=g[name].eq("T").sum(),
                    errors=g[name].eq("B").sum(),
                    agreement=g[name].eq("A").mean(),
                )
            )
    pd.DataFrame(summary).to_csv(out / "controls.csv", index=False)
    q = d[d.condition == "SS"].copy()
    q["gold_space"] = q.gold != q.gold.str.strip()
    q["reference_space"] = q.reference != q.reference.str.strip()
    q[q.gold_space | q.reference_space][
        ["id", "split", "gold_space", "reference_space"]
    ].to_csv(out / "whitespace.csv", index=False)

    for group, g in q.groupby("group"):
        candidates = [
            (r, getattr(r, k))
            for r in g.itertuples()
            for k in ("AS", "AV", "BS", "BV")
            if getattr(r, k)
        ]
        print(group, len(candidates), "candidate forms")
    print(d.groupby("condition").abs_gap.agg(["median", "max"]))
    with pd.ExcelWriter(out / "evidence.xlsx", engine="openpyxl") as writer:
        for title, frame in [
            ("规则对照", pd.DataFrame(summary)),
            (
                "空白复核",
                q[q.gold_space | q.reference_space][
                    ["id", "split", "gold_space", "reference_space"]
                ],
            ),
            (
                "逐对审计",
                d[
                    [
                        "id",
                        "split",
                        "condition",
                        "primary",
                        "group",
                        "a_words",
                        "b_words",
                        "abs_gap",
                        "a_rule",
                        "b_rule",
                        "long",
                        "short",
                        "exact",
                        "substring",
                        "rule_gold",
                        "question",
                        "rule",
                        "reference",
                        "a",
                        "b",
                    ]
                ],
            ),
        ]:
            frame.to_excel(writer, sheet_name=title, index=False)
            ws = writer.sheets[title]
            ws.freeze_panes = "B2"
            ws.auto_filter.ref = ws.dimensions
            from openpyxl.styles import PatternFill, Font

            for cell in ws[1]:
                ws.column_dimensions[cell.column_letter].width = (
                    42 if cell.column >= 16 else 21
                )
                cell.fill = PatternFill("solid", fgColor="112D41")
                cell.font = Font(color="FFFFFF", bold=True)


if __name__ == "__main__":
    main()
