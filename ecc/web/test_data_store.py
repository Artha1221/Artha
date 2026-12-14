import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from ecc.web import data_store as store


class DataStoreTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(store, "DEFAULT_DATA_ROOT", self.root))
        self.addCleanup(store.clear_cache)
        self.enterContext(patch.dict(os.environ, ARTHA_DATA_CDN_URL="", ARTHA_DATA_CACHE_TTL="300"))
        self.urlopen = self.enterContext(patch.object(store, "urlopen"))

    def test_missing(self):
        default = []
        self.assertIs(store.load_json("missing.json", default, data_root=self.root), default)
        with self.assertRaises(FileNotFoundError):
            store.load_json("missing.json", data_root=self.root, raise_on_missing=True)
        self.urlopen.assert_not_called()

    def test_remote_cache_and_local_precedence(self):
        os.environ["ARTHA_DATA_CDN_URL"] = " https://cdn.example/data/ "
        self.urlopen.return_value = io.BytesIO(b'{"remote": true}')
        name = "prices/M&M.json"
        for _ in range(2):
            self.assertEqual(store.load_json(name), {"remote": True})
        (self.root / "prices").mkdir()
        (self.root / name).write_text("[42]", encoding="utf-8")
        self.assertEqual(store.load_json(name), [42])
        self.urlopen.assert_called_once_with("https://cdn.example/data/prices/M%26M.json", timeout=5)

    @patch.object(store, "monotonic")
    def test_expiry_and_eviction(self, clock):
        os.environ.update(ARTHA_DATA_CDN_URL="https://cdn.example", ARTHA_DATA_CACHE_TTL="2")
        self.urlopen.side_effect = [io.BytesIO(str(i).encode()) for i in range(4)]
        with patch.object(store, "_MAX_ENTRIES", 1):
            clock.return_value = 10
            self.assertEqual(store.load_json("a.json"), 0)
            clock.return_value = 12
            self.assertEqual(store.load_json("a.json"), 1)
            self.assertEqual(store.load_json("b.json"), 2)
            self.assertEqual(store.load_json("a.json"), 3)

    def test_cdn_missing(self):
        os.environ["ARTHA_DATA_CDN_URL"] = "https://cdn.example"
        self.urlopen.side_effect = HTTPError("url", 404, "Missing", {}, None)
        self.assertEqual(store.load_json("missing.json", 0), 0)
        with self.assertRaises(FileNotFoundError):
            store.load_json("missing.json", raise_on_missing=True)

    def test_timeout_is_not_cached_as_missing(self):
        os.environ["ARTHA_DATA_CDN_URL"] = "https://cdn.example"
        self.urlopen.side_effect = [TimeoutError(), io.BytesIO(b"42")]
        with self.assertRaises(TimeoutError):
            store.load_json("retry.json")
        self.assertEqual(store.load_json("retry.json"), 42)

    def test_unsafe_paths_never_reach_cdn(self):
        os.environ["ARTHA_DATA_CDN_URL"] = "https://cdn.example"
        for path in ("../secret.json", r"prices\..\secret.json", "/secret.json", "C:/secret.json"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                store.load_json(path)
        self.urlopen.assert_not_called()
