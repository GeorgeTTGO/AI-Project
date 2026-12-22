import json
import unittest
from itertools import product
import numpy as np
import pandas as pd

from extend import CLAUSE, design, make_payload, OUT
from followup import majority, sign_flip


class ExtensionTests(unittest.TestCase):
    def test_prompt_boundary(self):
        jobs = design()
        self.assertEqual(len(jobs), 1680)
        self.assertEqual(len({k[1] for k in jobs}), 60)
        for (m, q, cond, probe), job in jobs.items():
            self.assertTrue(job[1].primary or job[1].group == "factual")
            body = make_payload(*job)
            prompt, content = body["messages"]
            self.assertEqual(CLAUSE in prompt["content"], probe.startswith("standard"))
            record = json.loads(content["content"])
            self.assertEqual(set(record), {"question", "constraint", "candidates"})
            answers = [job[1].a, job[1].b]
            self.assertEqual(
                record["candidates"], answers if probe.endswith("ab") else answers[::-1]
            )
            if probe.startswith("neutral"):
                standard = make_payload(m, job[1], probe.replace("neutral", "standard"))
                standard["messages"][0]["content"] = standard["messages"][0][
                    "content"
                ].replace(CLAUSE, "")
                self.assertEqual(standard, body)

    def test_sign_flip(self):
        for v in [[0, 0, 0], [0.125, -0.25, 0.125, 0.5], [1] * 7, [0.5, -0.5, 1]]:
            threshold = abs(sum(v))
            probs = [
                abs(np.dot(v, z)) >= threshold for z in product([-1, 1], repeat=len(v))
            ]
            self.assertEqual(sign_flip(v), np.mean(probs))

    def test_majority(self):
        for v in product("ABT", repeat=3):
            out = next((key for key in "ABT" if v.count(key) >= 2), "T")
            self.assertEqual(majority(*v), out)

    @unittest.skipUnless(
        (OUT / "paired_decisions.csv").exists(), "No archived follow-up yet"
    )
    def test_budget_pairing(self):
        df = pd.read_csv(OUT / "paired_decisions.csv")
        w = df.pivot(index=["model", "order", "id"], columns="method", values="calls")
        self.assertEqual(len(w), 480)
        self.assertTrue((w.B3 == w.Plain).all() and (w.B3 == w.Majority).all())
        self.assertEqual(w.B3.sum(), 998)
        self.assertTrue((w.B2 == w.RepeatTie).all() and w.B2.eq(2).all())
        base = df[~df.trigger].pivot(
            index=["model", "order", "id"], columns="method", values="pred"
        )
        self.assertTrue(
            base[["B1", "B2", "B3", "Plain", "Majority"]].nunique(axis=1).eq(1).all()
        )

    @unittest.skipUnless(
        (OUT / "factual_decisions.csv").exists(), "No archived factorial yet"
    )
    def test_factorial(self):
        df = pd.read_csv(OUT / "factual_decisions.csv")
        self.assertEqual(df.id.nunique(), 30)
        self.assertTrue(
            df.groupby(["model", "id", "setting", "order"])
            .condition.nunique()
            .eq(4)
            .all()
        )
        self.assertTrue(df.groupby("id").expected.nunique().eq(1).all())

    def test_route_logic(self):
        from routing import simulate
        from batch import MODELS

        calls = {
            (m, o): dict(pred="T", tokens=7, usd=0.001)
            for m in MODELS
            for o in ["ab", "ba"]
        }
        first, second, third, _ = MODELS
        self.assertTrue(all(row["calls"] <= 2 for row in simulate(calls)))
        calls[first, "ab"]["pred"] = "A"
        calls[second, "ab"]["pred"] = "A"
        calls[third, "ab"]["pred"] = "B"
        z = {
            d["method"]: (d["pred"], d["calls"], d["tokens"])
            for d in simulate(calls)
            if (d["lead"], d["second"], d["third"], d["order"])
            == (first, second, third, "ab")
        }
        self.assertEqual(
            z,
            dict(
                Direct=("A", 1, 7),
                SwapPeer=("A", 3, 21),
                PeerSame=("A", 2, 14),
                PeerSwap=("B", 3, 21),
            ),
        )

    @unittest.skipUnless((OUT / "routes.csv").exists(), "No archived replay yet")
    def test_route_costs(self):
        x = pd.read_csv(OUT / "routes.csv").set_index(["round", "method"])
        base = (
            pd.read_csv(OUT / "equal_calls.csv")
            .query("model=='All'")
            .set_index("method")
        )
        self.assertAlmostEqual(x.loc["B1", "SwapPeer"].calls, base.loc["B3"].calls)
        for r in ["B1", "Fresh"]:
            self.assertAlmostEqual(x.loc[r, "Direct"].hit, base.loc[r].agreement)
            self.assertAlmostEqual(x.loc[r, "Direct"].flip, base.loc[r].flip)
        self.assertTrue(np.allclose(x.hit - x.base, x.fixed - x.harmed))

    @unittest.skipUnless(
        (OUT / "order_pairs.csv").exists(), "No archived replication yet"
    )
    def test_order_invariance(self):
        pairs = pd.read_csv(OUT / "order_pairs.csv")
        self.assertEqual(len(pairs), 240)
        self.assertTrue(pairs.loc[~pairs.recurrent].extra.eq(0).all())
        self.assertTrue(pairs.loc[pairs.replicated].extra.eq(1).all())
        self.assertTrue(pairs.loc[pairs.reversed].extra.eq(-1).all())

    @unittest.skipUnless((OUT / "cases.csv").exists(), "No archived cases yet")
    def test_gate_ceiling(self):
        g = pd.read_csv(OUT / "cases.csv")
        c = pd.read_csv(OUT / "ceiling.csv").set_index("model").loc["All"]
        self.assertEqual(len(g), 240)
        self.assertEqual(g.gate.sum(), 19)
        self.assertEqual(c.outside_gate, 2 * g.locked_error.sum())
        self.assertEqual(c.errors, c.outside_gate + c.inside_gate)
        self.assertAlmostEqual(c.oracle, 1 - g.locked_error.mean())
        self.assertEqual(
            g.query("review=='Test-27' and B1_ab=='A' and B1_ba=='A'").shape[0], 3
        )

    @unittest.skipUnless((OUT / "robustness.csv").exists(), "No archive yet")
    def test_template_summary(self):
        q = pd.read_csv(OUT / "question_influence.csv")
        self.assertEqual(len(q), 30)
        self.assertEqual(sorted(q.groupby("frame").size()), [9, 9, 12])
        self.assertTrue(q.groupby("frame").delta.mean().lt(0).all())
        self.assertAlmostEqual(q.delta.mean(), -33 / 240)
        self.assertAlmostEqual(q.query("review=='Test-27'").delta.item(), -7 / 8)
        self.assertAlmostEqual(
            pd.read_csv(OUT / "template_sign.csv").p_template.item(), 0.25
        )
