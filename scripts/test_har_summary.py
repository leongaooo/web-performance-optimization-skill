"""合成 HAR 回归。运行 python -B -m unittest discover -s scripts。"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from har_summary import InvalidSample, summarize


def entry(second, kind, path, *, page="one", method="GET", status=200, size=10):
    """每个样本独立构造，允许打乱顺序、变换页面和模拟脱敏失败。"""
    return {
        "pageref": page,
        "startedDateTime": f"2026-01-01T00:00:{second:02d}.000Z",
        "_resourceType": kind,
        "request": {"method": method, "url": "https://private.invalid" + path},
        "response": {
            "status": status,
            "_transferSize": size,
            "content": {"text": "private content", "size": 999},
        },
    }


class SummaryTest(unittest.TestCase):
    def setUp(self):
        self.document = entry(1, "document", "/")
        self.marker = entry(5, "fetch", "/ready?token=private")
        self.log = {"entries": [self.document, self.marker]}

    def test_half_open_window_and_exact_path(self):
        self.log["entries"] += [
            entry(0, "script", "/old"),
            entry(1, "script", "/@vite/client?t=123", size=123),
            entry(2, "fetch", "/ready", method="OPTIONS"),
            entry(2, "fetch", "/ready-extra"),
            entry(3, "stylesheet", "/theme", size=0),
            entry(3, "font", "/font", size=-1),
            entry(4, "image", "/logo", size=None),
            entry(5, "script", "/late"),
        ]
        result = summarize(self.log, "/ready")
        self.assertEqual(result["document_to_marker_ms"], 4000)
        self.assertEqual(
            result["static"],
            {
                "count": 4,
                "by_type": {"script": 1, "stylesheet": 1, "font": 1, "image": 1},
                "transfer_bytes": 123,
                "missing_transfer_count": 2,
            },
        )
        self.assertCountEqual(
            result["warnings"],
            ["dev_client_or_hmr", "partial_transfer_bytes", "possible_timestamp_reload"],
        )

    def test_cancelled_is_not_inferred_from_zero(self):
        cancelled = entry(3, "fetch", "/ready", status=0)
        cancelled["response"]["_error"] = "net::ERR_ABORTED"
        self.log["entries"] += [
            cancelled,
            entry(4, "fetch", "/ready", status=0),
            entry(6, "fetch", "/ready", status=502),
        ]
        result = summarize(self.log, "/ready")
        self.assertEqual(result["document_to_marker_ms"], 2000)
        self.assertEqual(
            result["marker"],
            {"attempts": 4, "cancelled": 1, "unknown": 1, "failed": 1, "responded": 1},
        )

    def test_multiple_pages_require_selection(self):
        self.log["entries"].append(entry(2, "document", "/", page="two"))
        with self.assertRaisesRegex(InvalidSample, "Multiple pages"):
            summarize(self.log, "/ready")
        self.assertEqual(summarize(self.log, "/ready", "one")["marker"]["attempts"], 1)
        with self.assertRaisesRegex(InvalidSample, "No marker"):
            summarize(self.log, "/ready", "two")

    def test_ambiguous_or_invalid_baseline_rejected(self):
        other = entry(2, "fetch", "/ready")
        other["request"]["url"] = "https://other.invalid/ready"
        for rows in (
            [self.marker],
            [self.document, entry(0, "fetch", "/ready")],
            [self.document, self.marker, entry(2, "document", "/")],
            [entry(1, "document", "/", status=404), self.marker],
            [entry(1, "document", "/", status=204), self.marker],
            [self.document, self.marker, other],
            [self.document, self.marker, entry(2, "fetch", "/ready", method="POST")],
        ):
            with self.subTest(rows=len(rows)), self.assertRaises(InvalidSample):
                summarize({"entries": rows}, "/ready")

    def test_mime_fallback_and_timezone(self):
        script = entry(3, "script", "/lib")
        del script["_resourceType"]
        script["response"]["content"]["mimeType"] = "text/javascript; charset=utf-8"
        del script["response"]["_transferSize"]
        self.log["entries"].append(script)
        self.marker["startedDateTime"] = "2026-01-01T08:00:05.123+08:00"
        result = summarize(self.log, "/ready")
        self.assertEqual(result["document_to_marker_ms"], 4123)
        self.assertIn("mime_fallback", result["warnings"])
        self.assertEqual(result["static"]["missing_transfer_count"], 1)

    def test_cli_never_echoes_input(self):
        script = Path(__file__).with_name("har_summary.py")
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "private.har"
            for content, expected in [(json.dumps({"log": self.log}), 0), ("private", 2)]:
                source.write_text(content, encoding="utf-8-sig")
                run = subprocess.run(
                    [sys.executable, "-B", script, source, "--marker", "/ready"],
                    capture_output=True,
                )
                self.assertEqual(run.returncode, expected)
                self.assertNotIn(b"private", run.stdout + run.stderr)
                if expected == 0:
                    self.assertEqual(json.loads(run.stdout)["document_to_marker_ms"], 4000)


if __name__ == "__main__":
    unittest.main()
