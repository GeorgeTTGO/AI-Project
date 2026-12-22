"""Statistical and linkage checks for the follow-up."""

import unittest
from pathlib import Path
import pandas as pd
from sensitivity import mcnemar
from batch import MODELS


class SensitivityTests(unittest.TestCase):
    def test_exact(self):
        self.assertEqual(mcnemar(0, 0), 1)
        self.assertEqual(mcnemar(6, 1), 0.125)
        self.assertEqual(mcnemar(1, 7), 0.0703125)
        self.assertEqual(mcnemar(7, 1), mcnemar(1, 7))

    @unittest.skipUnless(
        Path("results/blind_checks.csv").exists(), "No follow-up archive"
    )
    def test_repeat_pairing(self):
        left = pd.read_csv("results/probes.csv").query("probe=='blind_ab'")
        right = pd.read_csv("results/blind_checks.csv").query("probe=='blind_ab'")
        self.assertEqual(len(left), 240)
        self.assertEqual(len(right), 240)
        index = ["id", "model"]
        pd.testing.assert_series_equal(
            left.set_index(index).digest.sort_index(),
            right.set_index(index).digest.sort_index(),
        )
        self.assertEqual(set(left.model), set(MODELS))
        both = pd.read_csv("results/blind_predictions.csv")
        self.assertEqual(len(both), 720)
        data = both.pivot(index=index, columns="method", values="agreement")
        self.assertTrue((data.B2 <= data.B1).all())
        self.assertTrue((both.query("method=='B2'").flip == False).all())
