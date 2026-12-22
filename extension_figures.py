"""Rebuild the follow-up figure and tables from the offline replay."""

import matplotlib.pyplot as plt
import pandas as pd
import numpy as np
from analysis import LABELS
from batch import MODELS
from followup import OUT
from tables import PAPER, emit, table


def read(name):
    return pd.read_csv(OUT / (name + ".csv"))


def render():
    eq = read("equal_calls").query("model=='All'").set_index("method")
    rows = []
    for key, title in [
        ("B1", "Direct"),
        ("RepeatTie", "Repeat + tie"),
        ("B2", "Swap + tie"),
        ("Plain", "Plain third"),
        ("Majority", "Majority"),
        ("B3", "Checklist"),
    ]:
        r = eq.loc[key]
        rows.append(
            [
                title,
                *[
                    f"{v*100:.2f}"
                    for v in [
                        r.agreement,
                        r.flip,
                        r.coverage,
                        r.accuracy_given_decision,
                    ]
                ],
                int(r.conflict_hits),
                f"{r.calls:.3f}",
                f"{r.tokens:.0f}",
                f"{r.usd_1000:.3f}",
            ]
        )
    emit(
        "matched",
        table(
            [
                "Method",
                "Agree",
                "Flip",
                "Cover",
                "Decided",
                "Hits",
                "Calls",
                "Tokens",
                r"\$/1k",
            ],
            rows,
            "Table 6. Reference-free results on 480 starting orders. Agree, Flip, Cover and Decided are percentages. Cover excludes ties. Decided measures agreement among non-ties. Hits counts correct choices on the 38 disputed orders. Usage per decision includes all logical calls.",
            size="footnotesize",
        ),
    )

    rates = (
        read("factorial")
        .query("setting=='blind'")
        .pivot(index="model", columns="condition", values="hit")
    )
    changes = (
        read("edits")
        .query("setting=='blind' and transition=='SV-VS'")
        .set_index("model")
    )
    rates.loc["All"] = rates.mean()
    rows = []
    for m in [*MODELS, "All"]:
        r = changes.loc[m]
        rows.append(
            [
                LABELS.get(m, m),
                *[f"{rates.loc[m,c]*100:.2f}" for c in ["SS", "SV", "VS", "VV"]],
                int(r.changes),
                int(r.gains),
                int(r.losses),
                f"{r.estimate*100:+.2f}",
            ]
        )
    emit(
        "factor",
        table(
            ["Judge", "SS", "SV", "VS", "VV", "Changed", "Gained", "Lost", r"$\Delta$"],
            rows,
            "Table 7. Percent agreement with the constructed winner, 60 ordered choices per judge per condition. Moving the expansion from the distractor to the winner (SV to VS) can change a choice without changing correctness. The final column gives the difference in percentage points.",
        ),
    )

    routes = read("routes").set_index(["round", "method"])
    rows = []
    for rnd in ["B1", "Fresh"]:
        for policy in ["Direct", "SwapPeer", "PeerSame", "PeerSwap"]:
            r = routes.loc[rnd, policy]
            rows.append(
                [
                    "I" if rnd == "B1" else "II",
                    policy,
                    *[
                        f"{100*u:.2f}"
                        for u in [r.hit, r.flip, r.tie, r.fixed, r.harmed, r.missed]
                    ],
                    f"{r.calls:.3f}",
                    f"{1000*r.usd:.3f}",
                ]
            )
        if rnd == "B1":
            rows.append([])
    emit(
        "routes",
        table(
            [
                "Run",
                "Policy",
                "Agree",
                "Flip",
                "Tie",
                "Fix",
                "Harm",
                "Miss",
                "Calls",
                r"\$/1k",
            ],
            rows,
            "Table 8. Human test pairs without references. Rates in percent. Fix and Harm count changes from wrong to right and vice versa as fractions of all ordered decisions. Miss counts wrong agreements that bypass review. Direct has no review gate. Cost uses listed rates.",
            size="footnotesize",
        ),
    )

    tests = (
        read("tests")
        .set_index("contrast")
        .loc[["Checklist minus plain", "Instruction minus neutral", "VS minus SV"]]
    )
    lo = (
        read("leave_one_out")
        .groupby("contrast")
        .estimate.agg(["min", "max"])
        .loc[tests.index]
        * 100
    )
    fig, ax = plt.subplots(figsize=(10.2, 3))
    y = np.array([2, 1, 0])
    a = tests.estimate.to_numpy() * 100
    ax.axvline(0, color="#687784", lw=1, ls="--")
    ax.hlines(y, 100 * tests.low, 100 * tests.high, color="#116d69", lw=2)
    ax.hlines(y, lo["min"], lo["max"], color="#a5c4cb", lw=9)
    ax.scatter(a, y, c="#102e46", s=48, zorder=4)
    ax.set_yticks(
        y, ["Checklist vs plain", "Instruction vs removal", "Winner vs distractor"]
    )
    for pos, r in zip(y, tests.itertuples()):
        ax.text(
            1.04,
            pos,
            f"{100*r.estimate:+.2f}  [{100*r.low:+.2f}, {100*r.high:+.2f}]",
            va="center",
            transform=ax.get_yaxis_transform(),
            fontsize=10,
        )
        ax.text(
            1.59,
            pos,
            f"{r.holm:.3f}",
            va="center",
            transform=ax.get_yaxis_transform(),
            fontsize=10,
        )
    for x, h in [(1.04, "Effect [95% interval]"), (1.59, "Holm p")]:
        ax.text(
            x, 2.65, h, va="center", transform=ax.get_yaxis_transform(), weight="bold"
        )
    ax.set_ylim(-0.45, 2.95)
    ax.set_xlabel("Change in agreement (percentage points)")
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.tick_params(axis="y", length=0, pad=9)
    ax.grid(axis="x", alpha=0.2)
    fig.subplots_adjust(left=0.20, right=0.64, bottom=0.21, top=0.95)
    for suffix in ["pdf", "png"]:
        fig.savefig(
            PAPER / ("contrasts." + suffix), dpi=190, metadata={"Creator": "XJ15"}
        )
    plt.close(fig)
    # 保留零效应题，模板内按题号排序
    q = read("question_influence").sort_values(["frame", "review"])
    fig, axes = plt.subplots(
        1,
        3,
        figsize=(10.4, 3.35),
        sharey=True,
        gridspec_kw={"width_ratios": [9, 12, 9]},
    )
    for ax, (name, g) in zip(axes, q.groupby("frame")):
        x = np.arange(len(g))
        y = g.delta.values * 8
        ax.bar(x, y, color=np.where(y < 0, "#0c6c68", "#aa4615"), width=0.72)
        ax.scatter(x[y == 0], y[y == 0], s=12, color="#4c6171")
        ax.axhline(0, lw=0.7, c="#46586a")
        ax.set_xticks(x, g.review.str[-2:], fontsize=9)
        ax.set_title(f'"{name} …"    {g.delta.mean()*100:+.2f} pp', fontsize=12)
        ax.spines[["top", "right", "bottom"]].set_visible(False)
        ax.tick_params(axis="x", length=0)
        ax.set_yticks([-8, -6, -4, -2, 0, 2])
        ax.set_ylim(-8.2, 2.1)
        ax.grid(axis="y", alpha=0.15)
    axes[0].set_ylabel("Net correct votes (out of 8)")
    fig.supxlabel(
        "Test question number, grouped by the first word of the expansion", fontsize=11
    )
    fig.subplots_adjust(bottom=0.21, top=0.86, left=0.07, right=0.99, wspace=0.16)
    for suffix in ["pdf", "png"]:
        fig.savefig(PAPER / ("frames." + suffix), dpi=180, metadata={"Creator": "XJ15"})
    plt.close(fig)


if __name__ == "__main__":
    render()
