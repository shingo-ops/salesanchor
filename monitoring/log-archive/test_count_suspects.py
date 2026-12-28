#!/usr/bin/env python3
"""数える道具の試験（K20）。失敗の知らせに値の中身は出さない。"""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import count_suspects  # noqa: E402
import rx  # noqa: E402

COUNT_PY = os.path.join(HERE, "count_suspects.py")

SECRET = [
    ("password=Hunter2xyz", {"C1"}),
    ('DB_PASS: "s3cr3tValue"', {"C1"}),
    ("設定password=abc123", {"C1"}),
    ("client_secret=Zq9xLmN0pQ", {"C1"}),
    ("api_key: AbCd1234EfGh", {"C1"}),
    ("認証pwd=abc12345", {"C1"}),
    ("password=abc12345\u3000rest", {"C1"}),
    ("token=9f8e7d6c5b4a", {"C2"}),
    ("変更token=a1b2c3d4e5f6", {"C2"}),
    ("Authorization: Bearer abc123def456ghi", {"C2"}),
    ("bearer a1b2c3d4", {"C2"}),
    ("Bearer\u3000x9y8z7w6v5", {"C2"}),
    ("Bearer\u00a0x9y8z7w6v5", {"C2"}),
    ("X-Hub-Signature-256: sha256=0123456789abcdef0123", {"C2"}),
    ("https://admin:p4ss/w0rd@db.example.com", {"C4"}),
    ("https://api.example.com/cb?access_token=AbC123xyz789", {"C2", "C5"}),
    ("key sk-ABCDEFGHIJKLMNOPQRSTUV", {"C6"}),
    ("jwt eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.abcDEF123", {"C6"}),
    ("redis-cli -h redis -a S3cretPass1 ping", {"C7"}),
    ("--requirepass Abcd1234", {"C7"}),
    ("password Hunter22x", {"C8"}),
    ("(b'cookie', b'sid=abc')", {"C9"}),
    ('"Zx8Qw7Er6Ty5Ui4Op3As2Df1Gh0JkLzXcVbNmQwErTy"', {"C3"}),
    ("https://discord.com/api/webhooks/123456789012345678/AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-AbCdEfGh", {"C3"}),
    ("pa\u017fsword=Abc12345", {"C1"}),
]

REDACTED = [
    "password=***",
    'DB_PASS: "***"',
    "設定password=***",
    "token=***",
    "Authorization: Bearer ***",
    "X-Hub-Signature-256: sha256=***",
    "https://admin:***@db.example.com",
    "https://api.example.com/cb?access_token=***",
    "key ***",
    "jwt ***",
    "redis-cli -h redis -a *** ping",
    "--requirepass ***",
    "(b'cookie', b'***')",
    "https://discord.com/api/webhooks/123456789012345678/***",
    "Cookie: ***",
]

NORMAL = [
    "Failed password for invalid user admin from 10.0.0.1 port 22 ssh2",
    "sudo: ubuntu : TTY=pts/0 ; PWD=/home/ubuntu ; USER=root ; COMMAND=/usr/bin/ls",
    "Accepted publickey for ubuntu from 10.0.0.2 port 51234 ssh2: ED25519 SHA256:AbCdEfGhIjKlMnOpQrStUvWxYz0123456789abcdefg",
    "commit 3f2a9c1b7e4d5f60812a3b4c5d6e7f8091a2b3c4",
    "container 0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef started",
    "csrf token: missing",
    "Invalid token: expired",
    "max_tokens=4096",
    "missing bearer token",
    "WWW-Authenticate: Bearer realm=api",
    "GET /assets/index-AbC123.js 200",
    "task-celery-worker-heartbeat-check ok",
    "compass: north author: bob passed=12",
    "token: /var/lib/x",
    "日本語だけの行です\u3000全角の空白あり",
    "user mail https://example.com/u?email=a@example.com",
    "token_refresh: success",
    "authorization: required",
    "tab\u000bseparated line",
]

ALLOWED = [
    ("risk-assessment-pipeline-abcdefghijklmnop", {"C3"}),
    ("GET /search?sort_key=created_at 200", {"C5"}),
    ("http://db.internal:5432/app@prod", {"C4"}),
]

KEPT = [
    ("password Hunter22x", {"C8"}),
    ("GET /register/AbCdEfGhIjKlMnOpQrStUvWxYz0123456789AbCdEf 200", {"C3"}),
    ("bearer a1b2c3d4", {"C2"}),
    ("Bearer\u3000x9y8z7w6v5", {"C2"}),
    ("Bearer\u00a0x9y8z7w6v5", {"C2"}),
]

FAKE_VALUES = [
    "Hunter2xyz", "s3cr3tValue", "Zq9xLmN0pQ", "AbCd1234EfGh", "9f8e7d6c5b4a",
    "a1b2c3d4e5f6", "abc123def456ghi", "x9y8z7w6v5", "0123456789abcdef0123",
    "p4ss/w0rd", "AbC123xyz789", "sk-ABCDEFGHIJKLMNOPQRSTUV", "S3cretPass1",
    "Abcd1234", "Hunter22x", "Zx8Qw7Er6Ty5Ui4Op3As2Df1Gh0JkLzXcVbNmQwErTy",
]


def _rules_of(line):
    return {hit[0] for hit in count_suspects.scan_line(line)}


class CountSuspectsTest(unittest.TestCase):
    def _assert_rule_sets(self, name, samples):
        bad = []
        for index, (line, expected) in enumerate(samples):
            actual = _rules_of(line)
            if actual != expected:
                bad.append(f"{name}[{index}] expected={sorted(expected)} actual={sorted(actual)}")
        self.assertFalse(bad, "; ".join(bad))

    def _assert_zero(self, name, lines):
        bad = []
        for index, line in enumerate(lines):
            actual = _rules_of(line)
            if actual:
                bad.append(f"{name}[{index}] actual={sorted(actual)}")
        self.assertFalse(bad, "; ".join(bad))

    def test_secret_hits_exact(self):
        self._assert_rule_sets("SECRET", SECRET)

    def test_redacted_zero(self):
        self._assert_zero("REDACTED", REDACTED)

    def test_normal_zero(self):
        self._assert_zero("NORMAL", NORMAL)

    def test_allowed_normal_hits(self):
        self._assert_rule_sets("ALLOWED", ALLOWED)

    def test_kept_forms_hit(self):
        self._assert_rule_sets("KEPT", KEPT)

    def test_cli_never_prints_values(self):
        result = subprocess.run(
            [sys.executable, COUNT_PY],
            input="\n".join(line for line, _ in SECRET),
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0)
        leaked = [
            index
            for index, value in enumerate(FAKE_VALUES)
            if value in result.stdout or value in result.stderr
        ]
        self.assertFalse(leaked, f"出力に含まれる FAKE_VALUES の番号: {leaked}")
        self.assertEqual(
            result.stdout.splitlines()[-3:],
            [
                "# lines=25",
                "# hits C1=8 C2=8 C3=2 C4=1 C5=1 C6=2 C7=2 C8=1 C9=1",
                "# not_allowlisted=26",
            ],
        )

    def test_allowlist_marks_row(self):
        line = ALLOWED[0][0]
        rule, prefix, value_len, _ = count_suspects.scan_line(line)[0]
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "allow.tsv")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(f"{rule}\t{prefix}\t{value_len}\ttest\n")
            result = subprocess.run(
                [sys.executable, COUNT_PY, "--allowlist", path],
                input=line,
                capture_output=True,
                text=True,
            )
        self.assertEqual(result.returncode, 0)
        rows = [row.split("\t") for row in result.stdout.splitlines()]
        marked = [row for row in rows if row[:3] == [rule, prefix, str(value_len)]]
        self.assertEqual(len(marked), 1)
        self.assertEqual(marked[0][5], "1")
        self.assertIn("# not_allowlisted=0", result.stdout.splitlines())

    def test_prefix_mask(self):
        hits = count_suspects.scan_line("user=abcdefgh123 password=Hunter2xyz")
        self.assertEqual(hits, [("C1", "user=# #=", 10, "ad")])

    def test_prefix_mask_two_values(self):
        cases = [
            (
                "password=Hunter2xyz api_key: AbCd1234EfGh",
                [("C1", "#=", 10, "ad"), ("C1", "#=# api_key: ", 12, "ad")],
            ),
            ("id=ab12 password=Hunter2xyz", [("C1", "id=# #=", 10, "ad")]),
            (
                "password=p4ss/w0rd token=9f8e7d6c5b4a",
                [("C1", "#=", 9, "ads"), ("C2", "#=# token=", 12, "ad")],
            ),
        ]
        for index, (line, expected) in enumerate(cases):
            self.assertEqual(count_suspects.scan_line(line), expected, f"case[{index}]")

    def test_prefix_mask_no_value_leak(self):
        # design.md §2-2 第 7.3 版: 区切りの後の空白・引用符、=/、C9 の後ろ、短い Bearer の値も前の部分に残さない
        cases = [
            ("id: ab12 password=Hunter2xyz", [("C1", "id: # #=", 10, "ad")]),
            ("{'sid': 'q/1z', 'password': 'Hunter2xyz'}", [("C1", "{'sid': '#', '#': '", 10, "ad")]),
            ('{"sid": "q/1z", "password": "Hunter2xyz"}', [("C1", '{"sid": "#", "#": "', 10, "ad")]),
            ("sid = q/1z password=Hunter2xyz", [("C1", "sid = # #=", 10, "ad")]),
            ("pw=/a1b2 password=Hunter2xyz", [("C1", "pw=# #=", 10, "ad")]),
            (
                "(b'cookie', b'q/1z') password=Hunter2xyz",
                [("C1", "(##') #=", 10, "ad"), ("C9", "(", 13, "as")],
            ),
            ("Bearer ab/12+c password=Hunter2xyz", [("C1", "# # #=", 10, "ad")]),
            ("pw=ab#12 password=Hunter2xyz", [("C1", "pw=### #=", 10, "ad")]),
            ("pw=ab,c1 password=Hunter2xyz", [("C1", "pw=#,# #=", 10, "ad")]),
        ]
        for index, (line, expected) in enumerate(cases):
            self.assertEqual(count_suspects.scan_line(line), expected, f"case[{index}]")

    def test_go_compat_space(self):
        single = rx.go_compat(r"a\sb")
        for index, text in enumerate(["a b", "a\tb"]):
            self.assertIsNotNone(single.search(text), f"match[{index}]")
        for index, text in enumerate(["a\u000bb", "a\u3000b", "a\u00a0b"]):
            self.assertIsNone(single.search(text), f"no match[{index}]")
        in_class = rx.go_compat(r"[\s,]x")
        for index, text in enumerate([" x", ",x"]):
            self.assertIsNotNone(in_class.search(text), f"class match[{index}]")
        self.assertIsNone(in_class.search("\u3000x"))

    def test_go_compat_rejects_upper_s(self):
        with self.assertRaises(ValueError):
            rx.go_compat(r"a\Sb")

    def test_go_compat_word_boundary_ascii(self):
        self.assertIsNotNone(rx.go_compat(r"\bpassword=").search("設定password="))

    def test_fold(self):
        self.assertEqual(rx.fold("pa\u017fsword \u212aey"), "password key")


if __name__ == "__main__":
    unittest.main()
