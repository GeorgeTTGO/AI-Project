"""Regenerate numerical tables for the paper from audited outputs."""

from pathlib import Path
import pandas as pd
from analysis import LABELS, MODELS, OUT
from summarize import PRICES

PAPER = Path("paper")
METHODS = ["B0", "B1", "B2", "B3"]


def emit(name, body):
    (PAPER / (name + ".tex")).write_text(body + "\n")


def table(headers, data, caption, size="small"):
    def line(x):
        return " & ".join(map(str, x)) + r" \\"

    rows = [
        r"\begin{center}",
        "\\" + size,
        r"\begin{tabular}{l" + "r" * (len(headers) - 1) + "}",
        r"\toprule",
        line(headers),
        r"\midrule",
    ]
    for row in data:
        rows.append(line(row) if row else r"\midrule")
    return "\n".join(
        rows
        + [
            r"\bottomrule",
            r"\end{tabular}",
            r"\end{center}",
            r"\captionline{" + caption + "}",
        ]
    )


def collect(file):
    return pd.read_csv(OUT / (file + ".csv"))


def render():
    summary = (
        collect("protocols").query("scope=='primary'").set_index(["model", "method"])
    )
    main = []
    confusion = []
    for m in MODELS:
        if main:
            main.append([])
        cm = pd.read_csv(OUT / m / "test" / "confusion.csv").query("target=='human'")
        counts = []
        for b in METHODS:
            r = summary.loc[m, b]
            main.append(
                [
                    LABELS[m] if b == "B0" else "",
                    b,
                    *[f"{100*x:.2f}" for x in [r.agreement, r.flip, r.tie]],
                    f"{r.calls:.2f}",
                    f"{r.tokens:.1f}",
                    f"{r.usd_est*1000:.3f}",
                ]
            )
            mat = cm[cm.method == b].set_index("truth")
            assert mat.loc["T", ["A", "B", "T"]].sum() == 0
            counts.append(
                " / ".join(
                    ",".join(str(int(mat.loc[t, c])) for c in "ABT") for t in "AB"
                )
            )
        confusion.append([LABELS[m], *counts])
    emit(
        "primary",
        table(
            ["Model", "Rule", "Agree", "Flip", "Tie", "Calls", "Tokens", r"\$/1k"],
            main,
            r"Table 2. Percent agreement, flips and ties on 60 human pairs. Calls and tokens are per decision. Estimated USD per 1,000 decisions uses each response’s input and output token counts and listed rates.",
        ),
    )
    emit(
        "confusion",
        table(
            ["Model", *METHODS],
            confusion,
            "Table 9. For each method, the first triple counts A, B and tie predictions on human A. The second counts them on human B. Both directions contribute, hence 48 A and 72 B. All human tie rows are zero.",
            "footnotesize",
        ),
    )
    delta = collect("test-summary").query("method=='B3'").set_index("model")
    text = []
    for m in MODELS:
        r = delta.loc[m]
        text.append(
            f"{LABELS[m]} {100*r.delta:+.2f} [{100*r.lower:+.2f}, {100*r.upper:+.2f}]"
        )
    emit(
        "inference",
        r"B3 minus B1, in percentage points with 95\% paired bootstrap intervals: "
        + ", ".join(text)
        + r". A constant observed difference has a degenerate bootstrap interval. With zero events in 60 independent questions, the one-sided 95\% binomial upper bound is still $1-0.05^{1/60}=4.87\%$. This is a sensitivity calculation under an independence assumption. It cannot establish equivalence.",
    )
    changes = collect("length_changes")
    items = []
    for m in MODELS:
        x = changes[(changes.model == m) & (changes.method == "B1")]

        def n(scope, t):
            return int(
                x[(x.scope == scope) & (x.transition == t)].changed_orders.item()
            )

        items.append(
            [
                LABELS[m],
                n("all", "SS-SV"),
                n("factorial", "SS-SV"),
                n("factorial", "SS-VS"),
                n("factorial", "SV-VV"),
                n("factorial", "VS-VV"),
            ]
        )
    emit(
        "length",
        table(
            ["B1", "SS to SV (all)", "SS to SV", "SS to VS", "SV to VV", "VS to VV"],
            items,
            "Table 3. Changed order-specific decisions. Denominator 120 for the first numeric column and 76 for each matched contrast on 38 questions. The two orders are paired, not independent observations.",
            "small",
        )
        + "\n"
        + r"\input{lengthnote}",
    )
    if (OUT / "diagnostics.csv").exists():
        z = collect("diagnostics").query("scope=='all'").set_index("model")
        stats = []
        for m in MODELS:
            r = z.loc[m]
            stats.append(
                [
                    LABELS[m],
                    *[
                        f"{100*s:.2f}"
                        for s in [
                            r.same_order_change,
                            r.identical_tie,
                            r.hit,
                            r.flip,
                            r.reference_gap,
                        ]
                    ],
                ]
            )
        emit(
            "diagnostic",
            table(
                [
                    "Model",
                    "Repeat change",
                    "Copy tie",
                    "Blind agree",
                    "Blind flip",
                    "Gap",
                ],
                stats,
                "Table 4. Repeat and copy use the reference. Gap is reference-assisted minus reference-free B1 agreement, in percentage points. Blind denotes the absence of the reference.",
            )
            + "\n"
            + r"\input{diagnote}",
        )
    prices = collect("price_estimates").set_index("model")
    dev = collect("dev-usage").set_index("model")
    rows = []
    for m in MODELS:
        r = prices.loc[m]
        rows.append(
            [
                LABELS[m],
                int(dev.loc[m, "requests"]),
                int(r.n),
                f"{int(r.prompt):,}",
                f"{int(r.completion):,}",
                f"{PRICES[m][0]:g}/{PRICES[m][1]:g}",
                f"{r.est_usd:.4f}",
            ]
        )
    emit(
        "accounting",
        table(
            ["Model", "Dev", "Test", "Input", "Output", "Rates", r"Test \$"],
            rows,
            "Table 10. Dev and Test count distinct saved core calls. Token totals and estimates are for Test only. Rates are listed USD per million input/output tokens. Probes and failed attempts are excluded.",
            "footnotesize",
        )
        + "\n"
        + r"\input{accountnote}",
    )


if __name__ == "__main__":
    render()


def blind_table():
    s = collect("sensitivity").set_index("model")
    w = collect("blind_summary").set_index(["model", "method"])
    rows = []
    for m in MODELS:
        r = s.loc[m]
        rows.append(
            [
                LABELS[m],
                int(r.swap),
                int(r["repeat"]),
                *[f"{100*w.loc[m,b].agreement:.2f}" for b in METHODS[1:]],
                f"{100*w.loc[m,'B3'].flip:.2f}",
                f"{w.loc[m,'B3'].calls:.2f}",
            ]
        )
    emit(
        "blindtable",
        table(
            ["Judge", "Reversed", "Repeated", "B1", "B2", "B3", "B3 flip", "Calls"],
            rows,
            "Table 5. Reversed and Repeated count changed B1 judgments out of 60. B1--B3 show percent agreement without the reference. Final columns show B3 flip percentage and calls per decision.",
            "footnotesize",
        ),
    )


if __name__ == "__main__":
    blind_table()
