"""Regression tests independent of private labels and paid services."""

from pathlib import Path
from types import SimpleNamespace
import unittest
import pandas as pd
from analysis import MODELS, check_replay
from batch import frozen
from repair import repair


class ResultTests(unittest.TestCase):
    def test_repair(self):
        row = SimpleNamespace(
            params='{"key":"answer"}', group="json_format", a="42", b='{"answer":"42"}'
        )
        self.assertEqual(repair(row, "T"), "B")
        self.assertEqual(repair(row, "A"), "A")
        row.a = row.b
        self.assertEqual(repair(row, "T"), "T")
        row.params = ""
        self.assertEqual(repair(row, "T"), "T")

    @unittest.skipUnless(Path("results/test.csv").exists(), "No archived test results")
    def test_replay(self):
        data, _ = frozen()
        for model in MODELS:
            check_replay(model, data.query("split=='test'"))

    @unittest.skipUnless(Path("results/test.csv").exists(), "No archived test results")
    def test_metrics(self):
        for model in MODELS:
            folder = Path("results") / model / "test"
            df = pd.read_csv(folder / "predictions.csv")
            self.assertEqual(len(df), 196 * 4)
            self.assertEqual(df[df.primary].id.nunique(), 60)
            for _, g in df.groupby(["id", "condition"]):
                by = g.set_index("method")
                conflict = by.at["B1", "ab"] != by.at["B1", "ba"]
                self.assertEqual(by.at["B3", "calls"], 2 + int(conflict))
                self.assertEqual(
                    by.at["B2", "ab"], "T" if conflict else by.at["B1", "ab"]
                )
                self.assertEqual(by.at["B2", "ab"], by.at["B2", "ba"])
                self.assertEqual(by.at["B0", "ab"], by.at["B0", "ba"])
            matrix = pd.read_csv(folder / "confusion.csv").query("target=='human'")
            for _, row in matrix.groupby("method"):
                self.assertEqual(row[["A", "B", "T"]].values.sum(), 120)
