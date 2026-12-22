import json
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from diagnostics import payload, request
from batch import MODELS


class TestBlind(unittest.TestCase):
    def test_blind_check(self):
        row = SimpleNamespace(
            a="London",
            b="Paris",
            reference="SECRET",
            question="Capital of France?",
            rule="",
            id="fixture",
        )
        for suffix, winner in [("ab", "2"), ("ba", "1")]:
            job = MODELS[0], row, "blind_check_" + suffix
            body = payload(*job)
            self.assertNotIn("SECRET", json.dumps(body))
            self.assertNotIn("reference", json.dumps(body))
            self.assertIn("fact1", body["messages"][0]["content"])
            result = dict(fact1=True, fact2=True, rule1=True, rule2=True, winner=winner)
            with patch("diagnostics.send_paced") as send:
                send.return_value.is_success = True
                send.return_value.json.return_value = {
                    "choices": [{"message": {"content": json.dumps(result)}}]
                }
                item = request(SimpleNamespace(post=None), job)
                self.assertEqual(item["decision"], "B")
