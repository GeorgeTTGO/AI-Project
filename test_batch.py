import json
import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
import pandas as pd
from batch import MODELS, frozen
from diagnostics import PROBES, payload
from experiment import Judge
from formal import BOOK, reviewed
from teamo import config


class FrozenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d, cls.v = frozen()

    @unittest.skipUnless(BOOK.exists(), "Private source workbook")
    def test_source(self):
        data, votes = reviewed()
        pd.testing.assert_frame_equal(data, self.d[data.columns])
        pd.testing.assert_frame_equal(votes.drop(columns="differences"), self.v)

    def test_split(self):
        self.assertEqual(self.d.question.nunique(), 80)
        self.assertEqual(
            self.d.groupby("split").size().to_dict(), {"dev": 68, "test": 196}
        )
        self.assertEqual(self.d.groupby("id").primary.sum().tolist(), [1] * 80)
        self.assertTrue(self.v.index.is_unique)
        self.assertEqual(self.d.groupby("id").split.nunique().max(), 1)

    def test_probes(self):
        row = next(self.d.itertuples())
        for model in MODELS:
            fields = {}
            for probe in PROBES:
                body = payload(model, row, probe)
                fields[probe] = json.loads(body["messages"][1]["content"])
                expected = {"question", "constraint", "candidates"}
                if not probe.startswith("blind"):
                    expected.add("reference")
                self.assertEqual(set(fields[probe]), expected)
            self.assertEqual(
                fields["blind_ab"]["candidates"], fields["blind_ba"]["candidates"][::-1]
            )
            self.assertEqual(fields["identical"]["candidates"], [row.reference] * 2)

    @patch.dict("os.environ", {"TEAMOROUTER_API_KEY": "dummy"})
    def test_replay(self):
        row = next(self.d.itertuples())
        with TemporaryDirectory() as tmp:
            judge = Judge(config(MODELS[0], verify=False), Path(tmp), 1)
            with patch.object(judge.client, "post") as post:
                post.return_value.json.return_value = dict(
                    choices=[{"message": {"content": '{"winner":"1"}'}}]
                )
                post.return_value.status_code = 200
                judge.ask(row, "pair", row.a, row.b)
                self.assertEqual(
                    post.call_args.kwargs["json"], payload(MODELS[0], row, "repeat")
                )
            judge.client.close()
