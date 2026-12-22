import unittest
from unittest.mock import patch
import httpx
import teamo


class TeamoTest(unittest.TestCase):
    @patch.dict("os.environ", {teamo.KEY: "dummy"})
    @patch("teamo.httpx.get")
    def test_catalog(self, get):
        url = "https://api.teamorouter.com/v1/models"
        get.return_value = httpx.Response(
            200,
            request=httpx.Request("GET", url),
            json={"data": [{"id": "test/model"}]},
        )
        cfg = teamo.config("test/model")
        get.assert_called_once_with(
            url, headers={"Authorization": "Bearer dummy"}, timeout=20
        )
        self.assertEqual(cfg["url"], "https://api.teamorouter.com/v1/chat/completions")
        self.assertNotIn("dummy", str(cfg))
        with self.assertRaises(ValueError):
            teamo.config("unknown")
