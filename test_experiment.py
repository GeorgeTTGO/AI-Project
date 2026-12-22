import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
import pandas as pd
from experiment import Judge, design, annotations, evaluate, mapped, validate
from run import report


class TestJudge(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.df = design()

    def test_design(self):
        df = self.df
        self.assertEqual(len(df), 666)
        self.assertEqual(
            df[df.primary].groupby(["split", "condition"]).size().tolist(),
            [10, 10, 30, 30],
        )
        self.assertEqual(df.groupby("id").split.nunique().max(), 1)
        self.assertEqual(df[df.condition == "VV"].shape[0], 133)
        self.assertEqual(df[df.primary].id.nunique(), 80)

    def test_order(self):
        for val, expected in zip("12T", "BAT"):
            self.assertEqual(mapped({"output": {"winner": val}}, True), expected)
        for obj, mode in [
            ({"winner": "A"}, "pair"),
            ({"score": True}, "single"),
            ({"winner": "1"}, "check"),
        ]:
            with self.assertRaises(ValueError):
                validate(obj, mode)

    def test_annotation_and_report(self):
        d = self.df
        self.assertTrue(annotations(d, self.root).human.eq("").all())
        truth = d[d.primary].set_index("id").a
        for i in (1, 2):
            f = self.root / f"rater{i}.csv"
            rows = pd.read_csv(f, keep_default_na=False, dtype=str)
            rows["vote"] = [
                "L" if r.left == truth[r.id] else "R" for r in rows.itertuples()
            ]
            if i == 2:
                rows.loc[0, "vote"] = "T"
            rows.to_csv(f, index=False)
        self.assertEqual(annotations(d, self.root).human.eq("A").sum(), 79)
        f = self.root / "adjudication.csv"
        rows = pd.read_csv(f, keep_default_na=False, dtype=str)
        rows["vote"] = "T"
        rows.to_csv(f, index=False)
        votes = annotations(d, self.root)
        self.assertEqual(votes.human.eq("T").sum(), 1)
        dev = d[d.split == "dev"]
        results = pd.DataFrame(evaluate(dev, Judge(None, self.root, 0)))
        b2 = results[results.method == "B2"]
        self.assertTrue(b2.ab.equals(b2.ba))
        report(dev, votes, results, self.root, "test")
        cm = pd.read_csv(self.root / "confusion.csv")
        self.assertEqual(cm[cm.target == "human"][["A", "B", "T"]].sum().sum(), 160)

    @patch.dict(os.environ, {"TEST_KEY": "dummy"})
    def test_http(self):
        cfg = dict(
            url="https://example.invalid/chat/completions",
            key_env="TEST_KEY",
            model="test",
        )
        judge = Judge(cfg, self.root, 4)
        judge.client.close()

        def respond(request):
            self.assertEqual(request.headers["authorization"], "Bearer dummy")
            if judge.calls == 1:
                return httpx.Response(429)
            content = "bad" if judge.calls == 2 else '{"winner":"2"}'
            return httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": content}}],
                    "usage": {"total_tokens": 99},
                },
            )

        with httpx.Client(
            transport=httpx.MockTransport(respond),
            headers={"Authorization": "Bearer dummy"},
        ) as client, patch("experiment.time.sleep"):
            judge.client = client
            r = next(self.df.itertuples())
            result = judge.ask(r, "pair", r.a, r.b)
            self.assertEqual(result["tokens"], 99)
            self.assertEqual(judge.calls, 3)
            judge.limit = 3
            self.assertEqual(judge.ask(r, "pair", r.a, r.b), result)
            with self.assertRaises(RuntimeError):
                judge.ask(r, "pair", r.b, r.a)
