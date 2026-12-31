#!/usr/bin/env python3
"""書き出しの道具 export_day.sh の試験（偽の logcli・curl・age を使う。docker も Loki も要らない）。"""
import gzip
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "export_day.sh")
DATE = "2026-08-01"
SAMPLE_KEY = "ghp_" + "a" * 36
LABELS = {"job": "docker", "container_name": "sample-" + SAMPLE_KEY}
TIMESTAMP = "2026-08-01T00:00:01.5Z"

FAKE_LOGCLI = """
import json, os, sys
args = sys.argv[1:]
start = [a for a in args if a.startswith("--from=")][0]
if "T00:00:00Z" in start:
    for _ in range(int(os.environ.get("FAKE_LINES", "2"))):
        print(os.environ["FAKE_ROW"])
sys.stderr.write(os.environ["FAKE_ROW"] + "\\n")
sys.exit(int(os.environ.get("FAKE_RC", "0")))
"""

FAKE_CURL = """
import json, os
count = os.environ.get("FAKE_EXPECTED", "2")
result = [] if count == "0" else [{"metric": {}, "value": [1, count]}]
print(json.dumps({"status": "success", "data": {"resultType": "vector", "result": result}}))
"""

FAKE_AGE = """
import os, sys
args = sys.argv[1:]
if len(args) != 4 or args[0] != "-R" or args[2] != "-o" or not os.path.isfile(args[1]):
    sys.exit(9)
with open(args[3], "wb") as handle:
    handle.write(sys.stdin.buffer.read())
"""


class ExportDayTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = self.temp.name
        self.archive = os.path.join(root, "archive")
        self.scratch = os.path.join(root, "scratch")
        os.mkdir(self.scratch)
        fakes = {}
        for name, body in (("logcli", FAKE_LOGCLI), ("curl", FAKE_CURL), ("age", FAKE_AGE)):
            path = os.path.join(root, name)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(f"#!{sys.executable}\n{body}")
            os.chmod(path, 0o755)
            fakes[name] = path
        row = {"labels": LABELS, "line": "push key " + SAMPLE_KEY + " 済み", "timestamp": TIMESTAMP}
        self.env = dict(
            os.environ,
            ARCHIVE_DIR=self.archive,
            LOGCLI=fakes["logcli"],
            CURL=fakes["curl"],
            AGE=fakes["age"],
            TMPDIR=self.scratch,
            FAKE_ROW=json.dumps(row, ensure_ascii=False),
        )
        self.day_file = os.path.join(self.archive, "2026", "08", DATE + ".jsonl.gz.age")
        self.tmp_file = os.path.join(self.archive, "2026", "08", "." + DATE + ".jsonl.gz.age.tmp")
        self.manifest = os.path.join(self.archive, "manifest.tsv")

    def run_export(self, **extra):
        result = subprocess.run(
            ["bash", SCRIPT, DATE],
            env=dict(self.env, **extra),
            capture_output=True,
            text=True,
            timeout=60,
        )
        # (e) 一時置き場は残らない / (f) 行の中身は出ない
        self.assertEqual(os.listdir(self.scratch), [])
        self.assertNotIn(SAMPLE_KEY, result.stdout)
        self.assertNotIn(SAMPLE_KEY, result.stderr)
        return result

    def manifest_rows(self):
        if not os.path.exists(self.manifest):
            return []
        with open(self.manifest, encoding="utf-8") as handle:
            return [line.rstrip("\n").split("\t") for line in handle]

    def assert_nothing_written(self):
        self.assertFalse(os.path.exists(self.day_file))
        self.assertEqual(self.manifest_rows(), [])

    def test_a_matching_counts_write_file_and_manifest(self):
        result = self.run_export()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRegex(
            result.stdout,
            r"\Aok date=2026-08-01 expected=2 exported=2 not_allowlisted=\d+ sha256=[0-9a-f]{64} bytes=\d+\n\Z",
        )
        files = [name for _, _, names in os.walk(self.archive) for name in names]
        self.assertEqual(sorted(files), [DATE + ".jsonl.gz.age", "manifest.tsv"])
        with open(self.day_file, "rb") as handle:
            data = handle.read()
        rows = [json.loads(line) for line in gzip.decompress(data).decode("utf-8").splitlines()]
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertEqual(list(row), ["labels", "line", "timestamp"])
            self.assertEqual(row["line"], "push key *** 済み")
            self.assertEqual(row["labels"], LABELS)
            self.assertEqual(row["timestamp"], TIMESTAMP)
        header, row = self.manifest_rows()
        expected_header = ["date", "expected", "exported"] + [f"hits_C{i}" for i in range(1, 10)]
        expected_header += ["not_allowlisted", "sha256", "written_at", "rewrites"]
        self.assertEqual(header, expected_header)
        self.assertEqual(len(row), len(header))
        self.assertEqual(row[:3], [DATE, "2", "2"])
        self.assertEqual(row[13], hashlib.sha256(data).hexdigest())
        self.assertEqual(row[15], "0")
        self.assertEqual(os.stat(self.archive).st_mode & 0o777, 0o700)

    def test_b_count_mismatch_stops(self):
        result = self.run_export(FAKE_EXPECTED="3")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("count_mismatch date=2026-08-01 expected=3 exported=2", result.stderr)
        self.assert_nothing_written()

    def test_c_logcli_failure_stops(self):
        result = self.run_export(FAKE_RC="7")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("logcli_failed hour=00 rc=7", result.stderr)
        self.assert_nothing_written()

    def test_d_second_run_skips(self):
        self.assertEqual(self.run_export().returncode, 0)
        os.utime(self.day_file, (1_000_000, 1_000_000))
        result = self.run_export()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "skip date=2026-08-01\n")
        self.assertEqual(os.stat(self.day_file).st_mtime, 1_000_000)
        self.assertEqual(len(self.manifest_rows()), 2)

    def test_e_existing_file_without_manifest_stops_and_removes_tmp(self):
        os.makedirs(os.path.dirname(self.day_file))
        with open(self.day_file, "wb") as handle:
            handle.write(b"old")
        result = self.run_export()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("exists_without_manifest date=2026-08-01", result.stderr)
        self.assertFalse(os.path.exists(self.tmp_file))
        with open(self.day_file, "rb") as handle:
            self.assertEqual(handle.read(), b"old")
        self.assertEqual(self.manifest_rows(), [])

    def test_unreadable_jsonl_stops_with_line_number_only(self):
        result = self.run_export(FAKE_ROW="not json " + SAMPLE_KEY)
        self.assertEqual(result.returncode, 2)
        self.assertIn("bad_jsonl line=1", result.stderr)
        self.assert_nothing_written()


if __name__ == "__main__":
    unittest.main()
