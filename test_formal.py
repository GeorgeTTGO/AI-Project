import json
import unittest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
import pandas as pd
import formal


@unittest.skipUnless(formal.BOOK.exists(), "requires review workbook")
class FormalTests(unittest.TestCase):
    def test_alignment(self):
        df, votes = formal.reviewed()
        self.assertEqual(df.groupby("split").size().to_dict(), dict(dev=68, test=196))
        self.assertEqual(votes.human.value_counts().to_dict(), {"A": 37, "B": 43})
        for split, n in [("dev", 20), ("test", 60)]:
            work = pd.read_excel(
                formal.BOOK, sheet_name=split.title(), dtype=str
            ).set_index("ID")
            main = df[df.primary & (df.split == split)]
            self.assertEqual(main.id.nunique(), n)
            for r in main.itertuples():
                self.assertEqual(
                    (r.a, r.b), tuple(work.loc[r.review_id, ["Answer A", "Answer B"]])
                )
                self.assertEqual(r.expected, votes.loc[r.id, "human"])
        self.assertIn("11.70 m/s", df[df.review_id == "Test-28"].reference.iloc[0])

    def test_mock_report(self):
        with TemporaryDirectory() as folder, patch.object(formal, "ROOT", Path(folder)):
            formal.run("mock", "dev", 0)
            root = Path(folder) / "mock"
            cm = pd.read_csv(root / "dev/confusion.csv")
            human = cm[(cm.target == "human") & (cm.method == "B1")]
            self.assertEqual(human[["A", "B", "T"]].sum(axis=1).tolist(), [26, 14, 0])
            for f in (root / "cache").glob("*.json"):
                payload = json.loads(f.read_text())["request"]
                data = json.loads(payload["messages"][1]["content"])
                self.assertEqual(
                    set(data), {"question", "constraint", "reference", "candidates"}
                )
