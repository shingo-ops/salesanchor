#!/usr/bin/env python3
"""ADR-1097 便2a: 書き出しの作業の定義に、中身を出す形が無いことの試験（design.md §3-1・K16）。"""
import os
import unittest

import yaml

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "log-archive-export.yml")
EXPORT_DAY = os.path.join(ROOT, "monitoring", "log-archive", "export_day.sh")
AGE_SHA256 = "63d2f666efd5456eff86c956449ecb322f2b6eb6c5a5af4714ebb318650867cd"
LOGCLI_SHA256 = "7850d566d2af10d7adf255ed9452de632ab20c0f269dc61fac7f70bed4d99e48"


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


class LogArchiveWorkflowTest(unittest.TestCase):
    def setUp(self):
        self.text = read(WORKFLOW)
        self.data = yaml.safe_load(self.text)
        self.jobs = list(self.data["jobs"].values())
        self.steps = [step for job in self.jobs for step in job["steps"]]

    def test_trigger_is_workflow_dispatch_only(self):
        # PyYAML は鍵の on を True と読む
        triggers = self.data.get("on", self.data.get(True))
        self.assertEqual(list(triggers), ["workflow_dispatch"])

    def test_runner_and_permissions(self):
        for job in self.jobs:
            self.assertEqual(job["runs-on"], ["self-hosted", "salesanchor-vps"])
            self.assertNotIn("permissions", job)
        self.assertEqual(self.data["permissions"], {"contents": "read"})

    def test_checkout_is_main_without_credentials(self):
        checkouts = [s for s in self.steps if str(s.get("uses", "")).startswith("actions/checkout@")]
        self.assertEqual(len(checkouts), 1)
        self.assertEqual(checkouts[0]["with"]["ref"], "main")
        self.assertIs(checkouts[0]["with"]["persist-credentials"], False)

    def test_forbidden_forms_are_absent(self):
        for word in ("set -x", "upload-artifact", "secrets."):
            self.assertNotIn(word, self.text)
        script = read(EXPORT_DAY)
        for word in ("set -x", "set -o xtrace"):
            self.assertNotIn(word, script)

    def test_inputs_are_not_written_into_run(self):
        for step in self.steps:
            self.assertNotIn("${{ inputs.", step.get("run", ""))

    def test_tool_hashes_are_pinned(self):
        self.assertIn(AGE_SHA256, self.text)
        self.assertIn(LOGCLI_SHA256, self.text)

    def test_logcli_output_goes_to_work_file(self):
        lines = [line.strip() for line in read(EXPORT_DAY).splitlines()]
        calls = [line for line in lines if line.startswith('"$LOGCLI"')]
        self.assertEqual(len(calls), 1)
        self.assertIn(' > "$WORK/', calls[0])
        self.assertIn(' 2> "$WORK/', calls[0])


if __name__ == "__main__":
    unittest.main()
