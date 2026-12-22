"""Verify strict remote endpoint, bucket, and secret environment variable guards."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.config import remote_config as rc


class TestConfigValidation(unittest.TestCase):
    def test_invalid_placeholder_endpoint_rejected(self):
        with self.assertRaises(ValueError):
            rc.endpoint("https://storage.example.invalid", "storage.endpoint")

    def test_plain_http_remote_endpoint_rejected(self):
        with self.assertRaises(ValueError):
            rc.endpoint("http://example.com", "storage.endpoint")

    def test_loopback_http_and_https_allowed(self):
        self.assertEqual(rc.endpoint("http://127.0.0.1:9000/", "storage.endpoint"), "http://127.0.0.1:9000")
        self.assertEqual(rc.endpoint("https://s3.example.com/", "storage.endpoint"), "https://s3.example.com")

    def test_missing_review_api_key_rejected(self):
        with (
            patch.dict(rc.REVIEW, base_url="https://api.example.com/v1"),
            patch.dict(os.environ, {"BLENDERCREATOR_REVIEW_API_KEY": ""}, clear=False),
        ):
            with self.assertRaises(ValueError):
                rc.review_config()


if __name__ == "__main__":
    unittest.main()
