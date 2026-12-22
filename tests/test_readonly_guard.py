"""Verify that readonly_downloader blocks every mutating S3 API before sending requests."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.storage import readonly_downloader as dl


class _PassedWhitelist(RuntimeError):
    """Sentinel raised at before-send to prove a read operation passed the whitelist."""


class TestReadOnlyS3Guard(unittest.TestCase):
    def test_write_operations_are_blocked_before_network(self):
        with (
            patch.dict(dl.remote.STORAGE, endpoint="http://127.0.0.1:9", bucket="test-only", profile=""),
            patch.object(dl, "BUCKET_NAME", "test-only"),
        ):
            client = dl.create_s3_client(1)
            blocked_ops = {
                "put_object": dict(Bucket="x", Key="k", Body=b""),
                "delete_object": dict(Bucket="x", Key="k"),
                "delete_objects": dict(Bucket="x", Delete={"Objects": [{"Key": "k"}]}),
                "copy_object": dict(Bucket="x", Key="k", CopySource="x/y"),
                "create_multipart_upload": dict(Bucket="x", Key="k"),
                "put_object_acl": dict(Bucket="x", Key="k", ACL="private"),
            }
            for op_name, kwargs in blocked_ops.items():
                with self.subTest(operation=op_name):
                    with self.assertRaises(PermissionError):
                        getattr(client, op_name)(**kwargs)

    def test_read_operations_pass_whitelist_gate(self):
        with (
            patch.dict(dl.remote.STORAGE, endpoint="http://127.0.0.1:9", bucket="test-only", profile=""),
            patch.object(dl, "BUCKET_NAME", "test-only"),
        ):
            client = dl.create_s3_client(1)

            def _abort_before_network(**kwargs):
                raise _PassedWhitelist("reached before-send")

            client.meta.events.register("before-send.s3.*", _abort_before_network)
            allowed_ops = {
                "head_object": dict(Bucket="x", Key="k"),
                "get_object": dict(Bucket="x", Key="k"),
                "list_objects_v2": dict(Bucket="x"),
            }
            for op_name, kwargs in allowed_ops.items():
                with self.subTest(operation=op_name):
                    with self.assertRaises(_PassedWhitelist):
                        getattr(client, op_name)(**kwargs)


if __name__ == "__main__":
    unittest.main()
