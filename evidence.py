"""Paired agreement differences in the reference-free follow-up."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from analysis import MODELS, LABELS, OUT


def plot():
    z = pd.read_csv(OUT / "blind_summary.csv")
    fig, ax = plt.subplots(figsize=(8.3, 2.65))
    ax.axvline(0, linewidth=1, color="#8598A1")
    for method, offset, c, label in [
        ("B2", 0.13, "#A44928", "Tie on conflict"),
        ("B3", -0.13, "#006C66", "Checklist"),
    ]:
        sub = z[z.method == method].set_index("model").loc[MODELS]
        x = np.array(sub.delta) * 100
        y = np.arange(4)[::-1] + offset
        ax.errorbar(
            x,
            y,
            xerr=np.vstack([x - 100 * sub.low, 100 * sub.high - x]),
            label=label,
            fmt="o",
            ms=5,
            color=c,
            capsize=3,
            lw=1.6,
        )
    ax.set_yticks([3, 2, 1, 0], [LABELS[m] for m in MODELS])
    ax.set_xticks([-15, -10, -5, 0, 5, 10])
    ax.set_xlim(-16, 11)
    ax.set_ylim(-0.5, 3.6)
    ax.set_xlabel("Agreement relative to direct comparison (percentage points)")
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color("#8598A1")
    ax.tick_params(length=0, pad=6)
    ax.legend(ncol=2, frameon=False, loc="lower center", bbox_to_anchor=(0.5, 0.965))
    fig.tight_layout(pad=0.4)
    fig.savefig("paper/effect.pdf")
    fig.savefig("paper/effect.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    plot()


def subgroup():
    z = pd.read_csv(OUT / "diagnostics.csv")
    fig, ax = plt.subplots(figsize=(7.6, 2.35))
    for j, (scope, c) in enumerate(
        [
            ("factual", "#006C66"),
            ("contains_keyword", "#967219"),
            ("json_format", "#3a5880"),
            ("max_words", "#ad4729"),
        ]
    ):
        sub = z[z.scope == scope].set_index("model").loc[MODELS]
        vals = (1 - sub.hit) * 100
        bars = ax.bar(
            np.arange(4) + (j - 1.5) * 0.17,
            vals,
            0.16,
            color=c,
            label={
                "factual": "Fact",
                "contains_keyword": "Keyword",
                "json_format": "JSON",
                "max_words": "Word limit",
            }[scope],
        )
        ax.bar_label(
            bars,
            labels=[f"{x:.1f}" if x > 0.001 else "" for x in vals],
            fontsize=9,
            padding=2,
        )
    ax.set_xticks(range(4), [LABELS[m] for m in MODELS])
    ax.set_ylim(0, 27)
    ax.set_ylabel("Disagreement (%)")
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.tick_params(length=0, pad=5)
    ax.legend(ncol=4, frameon=False, loc="lower center", bbox_to_anchor=(0.5, 0.96))
    fig.tight_layout(pad=0.3)
    fig.savefig("paper/subgroups.pdf")
    plt.close(fig)


if __name__ == "__main__":
    subgroup()
