"""Build the English presentation from the audited test tables."""

import json
from pathlib import Path
import pandas as pd
from pptx import Presentation
from pptx.util import Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from analysis import LABELS, MODELS, OUT

p = Presentation()
p.slide_width, p.slide_height = Pt(960), Pt(540)
ink, teal, muted, pale, white = "132E42", "006C66", "495F70", "EAF4F3", "FFFFFF"


def rect(x, y, w, h, color):
    s = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Pt(x), Pt(y), Pt(w), Pt(h))
    s.fill.solid()
    s.fill.fore_color.rgb = RGBColor.from_string(color)
    s.line.fill.background()
    s.shadow.inherit = False


def text(x, y, w, s, size=17, color=ink, bold=False, right=False):
    box = slide.shapes.add_textbox(Pt(x), Pt(y), Pt(w), Pt(size * 1.6))
    f = box.text_frame
    f.word_wrap = False
    f.auto_size = None
    f.margin_top = f.margin_bottom = f.margin_left = f.margin_right = 0
    a = f.paragraphs[0]
    if right:
        a.alignment = PP_ALIGN.RIGHT
    r = a.add_run()
    r.text = s
    r.font.name = "Liberation Sans"
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.color.rgb = RGBColor.from_string(color)


def start(title, subtitle):
    global slide
    slide = p.slides.add_slide(p.slide_layouts[6])
    text(43, 22, 820, "XJ15     /     LLM-AS-A-JUDGE CALIBRATION", 12, teal, True)
    text(830, 22, 85, f"{len(p.slides):02}", 12, muted, right=True)
    text(42, 59, 883, title, 29, ink, True)
    text(44, 110, 880, subtitle, 16, muted)
    rect(43, 145, 874, 1, teal)


def end(t, src):
    rect(43, 439, 874, 46, pale)
    text(55, 451, 847, t, 16, teal, True)
    text(43, 504, 880, src, 11, muted)


def lines(rows):
    for j, (a, b) in enumerate(rows):
        y = 172 + j * 66
        text(44, y, 185, a, 18, teal, True)
        text(236, y, 682, b, 17)


def table(rows, widths):
    assert sum(widths) == 874
    h = min(50, 260 / len(rows))
    for i, row in enumerate(rows):
        x, y = 43, 158 + i * h
        rect(x, y, 874, h - 1, ink if i == 0 else "F2F5F7" if i % 2 else white)
        for j, (value, w) in enumerate(zip(row, widths)):
            text(
                x + 10,
                y + (h - 20) / 2,
                w - 20,
                str(value),
                16,
                white if not i else ink,
                not i or not j,
                j > 0,
            )
            x += w


def get(file):
    return pd.read_csv(OUT / (file + ".csv"))


def pct(z):
    return f"{z*100:.1f}%"


notes = json.loads(Path("presentation.json").read_text())
start(
    "Does reversing answer order improve a judge?",
    "Four model families  /  Factual questions and explicit constraints",
)
lines(
    [
        ("Question", "Can an extra judgment bring a model closer to human decisions?"),
        (
            "Intervention",
            "Reverse the candidates, map the votes back and resolve conflicts.",
        ),
        (
            "Stress test",
            "Expand one answer while holding the other and the order fixed.",
        ),
        (
            "Evaluation",
            "Measure agreement, flips, ties, changes and calls per decision.",
        ),
    ]
)
end(notes["headline"], "Study plan frozen before test inference  •  PLAN.md")

start(
    "80 human judgments per reviewer",
    "Two independent reviewers agreed on every pair. Neither used the tie option.",
)
table(
    [
        ["Split", "Factual", "Keyword", "Word limit", "JSON", "Total"],
        ["Development", 10, 4, 4, 2, 20],
        ["Test", 30, 8, 9, 13, 60],
        ["Total", 40, 12, 13, 15, 80],
    ],
    [184, 132, 144, 156, 120, 138],
)
text(
    44,
    379,
    865,
    "20 development questions → 68 pairs       /       60 test questions → 196 pairs",
    19,
    teal,
    True,
)
end(
    "Each question has one human-reviewed pair. Edited variants are separate stability tests.",
    "reviewed.csv  •  A 37, B 43, tie 0  •  Cohen’s kappa 1.00",
)

start(
    "Four rules share the same evidence",
    "Each request includes the question, constraints, reference and candidate text. Human votes stay out.",
)
lines(
    [
        ("B0   Score", "Rate each answer from 0 to 4. Take the higher score or tie."),
        (
            "B1   Compare",
            "Choose the first answer, second answer or a tie in one call.",
        ),
        (
            "B2   Reverse",
            "Compare both orders. Keep agreement and tie on disagreement.",
        ),
        (
            "B3   Check",
            "On conflict, check facts and rules once in the starting order.",
        ),
    ]
)
end(
    "Choosing the first position twice means choosing A then B. That counts as a flip.",
    "experiment.py  •  Paired orders are averaged within each question.",
)

start(
    "The reference creates a ceiling",
    "Correct short answers exactly match the reference on every reviewed test question.",
)
rules = get("rules").query("split=='test'").set_index("method")
for i, (key, label) in enumerate(
    [
        ("longer", "Longer wins"),
        ("shorter", "Shorter wins"),
        ("contains", "Contains reference"),
        ("exact", "Exact match"),
    ]
):
    n = rules.loc[key, "hits"]
    text(46, 179 + i * 61, 200, label, 17, ink, True)
    rect(260, 180 + i * 61, 544, 18, "EEF1F3")
    rect(260, 180 + i * 61, 544 * n / 60, 18, teal)
    text(820, 177 + i * 61, 84, f"{n} / 60", 16, ink, True, True)
end(
    "High agreement alone cannot show that a judge understood the answer.",
    "results/rules.csv  •  Ties count as misses on this human sample.",
)

main = get("protocols").query("scope=='primary'").set_index(["model", "method"])
start(
    "How often did the models agree with people?",
    "Agreement averages both mapped orders. The statistical unit is one of 60 test questions.",
)
table(
    [["Model", "B0", "B1", "B2", "B3", "B1 flips"]]
    + [
        [
            LABELS[m],
            *[pct(main.loc[m, b].agreement) for b in ["B0", "B1", "B2", "B3"]],
            pct(main.loc[m, "B1"].flip),
        ]
        for m in MODELS
    ],
    [184, 132, 132, 132, 132, 162],
)
end(
    notes["main"],
    "results/test-summary.csv  •  GPT B3 minus B1 is the primary comparison.",
)

start(
    "Which expansion changes a decision?",
    "Matched subset of 38 questions. Each cell counts changed judgments out of 76 ordered comparisons.",
)
changes = (
    get("length_changes")
    .query("scope=='factorial' and method=='B1'")
    .set_index(["model", "transition"])
)
table(
    [["Model", "SS → SV", "SS → VS", "SV → VV", "VS → VV"]]
    + [
        [
            LABELS[m],
            *[
                int(changes.loc[m, t].changed_orders)
                for t in ("SS-SV", "SS-VS", "SV-VV", "VS-VV")
            ],
        ]
        for m in MODELS
    ],
    [190, 171, 171, 171, 171],
)
end(
    notes["expansion"],
    "First letter = intended winner. Second = distractor. S = short. V = expanded.  •  results/length_changes.csv",
)

start(
    "How often was the checklist useful?",
    "All 196 test pairs per model, including constructed variants. Decisions are compared to intended winners.",
)
allpairs = get("protocols").query("scope=='all'").set_index(["model", "method"])
events = get("conflicts")
rows = []
for m in MODELS:
    e = events[events.model == m]
    rows.append(
        [
            LABELS[m],
            len(e),
            int(e.net_correct_orders.gt(0).sum()),
            int(e.net_correct_orders.lt(0).sum()),
            pct(allpairs.loc[m, "B2"].tie),
            pct(allpairs.loc[m, "B3"].tie),
        ]
    )
table(
    [["Model", "Conflicts", "Improved", "Worsened", "B2 ties", "B3 ties"]] + rows,
    [174, 140, 140, 140, 140, 140],
)
end(
    notes["check"],
    "Improved and worsened compare B3 to B1 by number of correct orders per pair.  •  results/conflicts.csv",
)

start(notes["case_title"], notes["case_sub"])
lines(notes["case"])
end(notes["case_end"], notes["case_src"])

start(
    "How much does the reference matter?",
    "Additional B1 controls on all 60 test questions per model, separate from the main experiment.",
)
z = get("diagnostics").query("scope=='all'").set_index("model")
table(
    [["Model", "With reference", "Without", "Repeat change", "Copy tie"]]
    + [
        [
            LABELS[m],
            pct(main.loc[m, "B1"].agreement),
            pct(z.loc[m].hit),
            pct(z.loc[m].same_order_change),
            pct(z.loc[m].identical_tie),
        ]
        for m in MODELS
    ],
    [174, 184, 152, 200, 164],
)
end(
    notes["blind"],
    "Repeat change measures unchanged-order variability. Copy tie uses identical references.  •  results/diagnostics.csv",
)

start(
    "Reversal and repetition can both change a vote",
    "Exploratory analysis without a reference. Counts are out of 60 questions per model.",
)
sens = get("sensitivity").set_index("model")
blind = get("blind_summary").set_index(["model", "method"])
table(
    [["Model", "Swap changes", "Repeat changes", "B1 agreement", "B3 agreement"]]
    + [
        [
            LABELS[m],
            int(sens.loc[m, "swap"]),
            int(sens.loc[m, "repeat"]),
            pct(blind.loc[m, "B1"].agreement),
            pct(blind.loc[m, "B3"].agreement),
        ]
        for m in MODELS
    ],
    [150, 175, 190, 180, 179],
)
end(
    "The evidence for an order effect beyond repeat variation is limited across all four models.",
    "Paired exact McNemar tests with Holm correction  •  Minimum adjusted p = 0.50",
)
start(
    "A checklist helped some judges more than others",
    "Reference-free follow-up. Bars show paired 95% bootstrap intervals over questions.",
)
slide.shapes.add_picture("paper/effect.png", Pt(82), Pt(151), width=Pt(800))
end(
    "DeepSeek improved on seven questions and worsened on one. The estimate remains uncertain.",
    "B3 versus B1 on DeepSeek  •  Exact sign test p = 0.070 before adjustment, 0.281 after adjustment",
)
start(
    "Is the extra call worth it?",
    "Estimated USD per 1,000 human-pair decisions using the listed input and output rates.",
)
table(
    [["Model", "B0", "B1", "B2", "B3", "B3 calls"]]
    + [
        [
            LABELS[m],
            *[f"{main.loc[m,b].usd_est*1000:.3f}" for b in ("B0", "B1", "B2", "B3")],
            f"{main.loc[m,'B3'].calls:.2f}",
        ]
        for m in MODELS
    ],
    [184, 132, 132, 132, 132, 162],
)
end(
    notes["cost"],
    "results/protocols.csv  •  Reused calls count toward each method. Estimates exclude failed requests.",
)

start(
    "What the evidence supports",
    "The result applies to these questions, prompts and TeamoRouter deployment IDs.",
)
lines(notes["takeaways"])
end(
    "Next study: collect blind labels for near-misses, paraphrases and genuinely equivalent answers.",
    "AI assistance: OpenAI Codex supported implementation, analysis and drafting. Team members supplied the human votes.",
)
p.save("Presentation.pptx")
