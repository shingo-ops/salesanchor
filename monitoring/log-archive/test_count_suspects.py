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

LONG = "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789AbCdEf"

REQUEST_LINE_EXCLUDED = [
    f'1.2.3.4 - - [21/Dec/2026:00:00:00 +0000] "GET /{LONG} HTTP/1.1" 404 146 "-" "x"',
    f'1.2.3.4 - - [21/Dec/2026:00:00:00 +0000] "GET /x?q={LONG} HTTP/1.1" 301 162 "-" "x"',
    f'1.2.3.4 - - [21/Dec/2026:00:00:00 +0000] "GET /a/{LONG} HTTP/1.1" 200 1342 "-" "x"',
    f'1.2.3.4 - - [21/Dec/2026:00:00:00 +0000] "\\x16\\x03{LONG}" 400 150 "-" "-"',
    '1.2.3.4 - - [21/Dec/2026:00:00:00 +0000] "GET /a1b2c3/pass HTTP/1.1" 404 146 "-" "x"',
    f'INFO:     10.0.0.5:41234 - "GET /api/v1/x/{LONG} HTTP/1.1" 404 Not Found',
]

# 上の 6 行それぞれで当たって外れる式（design.md K20 (a)。`/pass` の行だけ C8）
REQUEST_LINE_EXCLUDED_RULES = [{"C3"}, {"C3"}, {"C3"}, {"C3"}, {"C8"}, {"C3"}]

REQUEST_LINE_COUNTED = [
    (f'1.2.3.4 - - [21/Dec/2026:00:00:00 +0000] "GET /cb?state={LONG} HTTP/1.1" 200 1342 "-" "x"', {"C3"}),
    (f'INFO:     10.0.0.5:41234 - "GET /api/v1/x?state={LONG} HTTP/1.1" 500 Internal Server Error', {"C3"}),
    (f"2026-12-21 00:00:00 INFO app: sheet {LONG}", {"C3"}),
    ('1.2.3.4 - - [21/Dec/2026:00:00:00 +0000] "GET /cb?token=9f8e7d6c5b4a HTTP/1.1" 404 146 "-" "x"', {"C2", "C5"}),
    (f'1.2.3.4 - - [21/Dec/2026:00:00:00 +0000] "GET /x HTTP/1.1" 404 146 "{LONG}" "x"', {"C3"}),
]

REQUEST_LINE_COUNTED_TOTAL = 6

DESIGN_MD = os.path.join(HERE, "..", "..", "docs", "handoff", "log-retention-archive", "design.md")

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
            result.stdout.splitlines()[-4:],
            [
                "# lines=25",
                "# hits C1=8 C2=8 C3=2 C4=1 C5=1 C6=2 C7=2 C8=1 C9=1",
                "# request_line_hits=0",
                "# not_allowlisted=26",
            ],
        )

    def test_request_line_excluded(self):
        # design.md §2-2 第 8.1 版: 受付の記録の頼まれた道の中の C3・C8 は外して別に数える
        bad = []
        for index, line in enumerate(REQUEST_LINE_EXCLUDED):
            hits = count_suspects.classify_line(line)
            if {hit[0] for hit in hits} != REQUEST_LINE_EXCLUDED_RULES[index] or not all(hit[4] for hit in hits):
                bad.append(f"excluded[{index}] {[(hit[0], hit[4]) for hit in hits]}")
        for index, (line, expected) in enumerate(REQUEST_LINE_COUNTED):
            hits = count_suspects.classify_line(line)
            counted = {hit[0] for hit in hits if not hit[4]}
            if counted != expected:
                bad.append(f"counted[{index}] expected={sorted(expected)} actual={sorted(counted)}")
        self.assertFalse(bad, "; ".join(bad))

    def test_cli_request_line_hits(self):
        lines = REQUEST_LINE_EXCLUDED + [line for line, _ in REQUEST_LINE_COUNTED]
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "allow.tsv")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("# rule\tprefix_mask\tvalue_len\treason\n")
            result = subprocess.run(
                [sys.executable, COUNT_PY, "--allowlist", path],
                input="\n".join(lines),
                capture_output=True,
                text=True,
            )
        self.assertEqual(result.returncode, 0)
        # 外した当たりも `# hits` の式ごとの数には入れる（design.md §2-2・K20 (d)）
        tail = result.stdout.splitlines()[-4:]
        self.assertEqual(
            tail,
            [
                f"# lines={len(lines)}",
                "# hits C1=0 C2=1 C3=9 C4=0 C5=1 C6=0 C7=0 C8=1 C9=0",
                f"# request_line_hits={len(REQUEST_LINE_EXCLUDED)}",
                f"# not_allowlisted={REQUEST_LINE_COUNTED_TOTAL}",
            ],
        )

    def test_allowlist_matches_design(self):
        # allowlist.tsv の中身は design.md §2-2「許可一覧に載せる形」の表と 1 文字ずつ同じ
        with open(DESIGN_MD, encoding="utf-8") as handle:
            text = handle.read()
        header = "| 式 | 前の部分を伏せた形 | 長さ | 鍵ではない理由 |"
        self.assertEqual(text.count(header), 1)
        expected = []
        for row in text.split(header, 1)[1].splitlines()[2:]:
            if not row.startswith("|"):
                break
            cells = row.split(" | ")
            mask = cells[1]
            self.assertTrue(mask.startswith("`") and mask.endswith("`"), f"design row {len(expected)}")
            expected.append((cells[0].removeprefix("| "), mask[1:-1], int(cells[2])))
        actual = []
        with open(os.path.join(HERE, "allowlist.tsv"), encoding="utf-8") as handle:
            for index, raw in enumerate(handle):
                row = raw.rstrip("\r\n")
                if not row or row.startswith("#"):
                    continue
                columns = row.split("\t")
                self.assertEqual(len(columns), 4, f"allowlist row {index}")
                self.assertTrue(columns[3], f"allowlist row {index} reason")
                actual.append((columns[0], columns[1], int(columns[2])))
        self.assertEqual(len(expected), 9)
        self.assertEqual(actual, expected)
        self.assertEqual(count_suspects.load_allowlist(os.path.join(HERE, "allowlist.tsv")), set(expected))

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
