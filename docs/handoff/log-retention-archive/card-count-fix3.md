# 実装カード 便1b の前 直し3: 受付の記録の頼まれた道の中の当たりを外して別に数え、許可一覧に 6 形を入れる

- 親: `docs/handoff/log-retention-archive/design.md`（正）§2-2 の「受付の記録の「頼まれた道」の中の当たり」と「許可一覧に載せる形」（第 8.1 版）。前のカードは `docs/handoff/log-retention-archive/card-count-fix2.md`。
- 状態: PO 実装承認済み（2026-12-29「1」: 攻撃の行を知らせの数から外す）。担当はクラウドの Sonnet。PR・審査・GO 記録・マージは Opus が行う。
- 読んだ節: docs/handoff/design-partner-card-ops/guards/00-common.md・guards/03-file.md・guards/04-worktree.md・guards/10-executor.md。
- 最初に「受領確認: 記録の保管 便1b の前 直し3」と報告する。報告の冒頭に「本報告はカード 記録の保管 便1b の前 直し3 の実行結果である」と書く。
- 本カードの許可・禁止は過去便の禁止条項をすべて上書きする。1便1目的（数える道具を第 8.1 版に合わせる）。

## なぜ（2026-12-29）

- 本番 7 日の受付の記録に、外からの攻撃の頼み（断った・回した・壊れた頼み）の道に長い文字の並びが 1,222 件あり、知らせが毎日鳴る。返事で中身を渡した行は 0 件だった（design.md §2-2）。PO が「1」で外すと決めた。
- 鍵でないと確かめた 6 形（design.md §2-2 の表）を許可一覧に入れる。

## 根拠（Opus が確かめた事実。2026-12-29）

- 下の差分を当てた写しを Opus が手元の Python で流した。試験 17 件 ok（今の 14 件のうち 1 件は出力の最後の行が 1 行増えたので見る行数だけ 3→4、ほかは期待値を変えずに ok。新しい 3 件も ok）。
- 当てた後の道具と許可一覧で、本番 7 日（2026-12-21〜12-27 UTC、1,326,470 行）を伏せた後に数えた。許可一覧に無い当たりは 7 日とも 0 件、外した当たり 1,222 件、許可一覧で通った当たり 771 件（design.md §11 と同じ）。
- 差分を当てた後の 3 本の SHA-256:
  - `count_suspects.py`: 9cd3f653708325898c1f9222bb54c48a94532f8c857699ee596ae3e9cf5059b3
  - `test_count_suspects.py`: 3c75f19ac38c81c3f5299e8d13bcf7e7a2ba199adb63d60cf7b729d2ffcf3a30
  - `allowlist.tsv`: 4041fd8798422ec0cb60119c68fe47fbb08fa77c4ecef2614aaff046119586c2

## 触るファイル（これ以外は 1 文字も変えない）

- `monitoring/log-archive/count_suspects.py`
- `monitoring/log-archive/test_count_suspects.py`
- `monitoring/log-archive/allowlist.tsv`

## やること

0. 場所: 依頼文のとおり、`release/log-archive-count-exclude` の作業場所を `git switch -C release/log-archive-count-exclude origin/release/log-archive-count-exclude` で用意する（merge はしない）。

1. 次の差分を、作業場所の一番上で `fix3.patch` という名前の一時ファイルに書き（リポジトリの外、たとえば /tmp に置く）、`git apply --check` の後に `git apply` で当てる。手で書き写さない。

```diff
--- a/monitoring/log-archive/count_suspects.py
+++ b/monitoring/log-archive/count_suspects.py
@@ -104,7 +104,38 @@
     return result
 
 
-def scan_line(line: str) -> list[tuple[str, str, int, str]]:
+# design.md §2-2 第 8.1 版「受付の記録の頼まれた道の中の当たり」: nginx と uvicorn の受付の記録だけを見る
+_ACCESS_LINES = [
+    re.compile(r'^[^\t\n\f\r ]+ [^\t\n\f\r ]+ [^\t\n\f\r ]+ \[[^\]]*\] "((?:[^"\x5c]|\x5c.)*)" (\d{3}) ', re.ASCII),
+    re.compile(r'^INFO: +[^\t\n\f\r ]+ - "((?:[^"\x5c]|\x5c.)*)" (\d{3}) ', re.ASCII),
+]
+_REQUEST = re.compile(r"^[A-Z]+ /[^ ]* HTTP/\d(?:\.\d)?$", re.ASCII)
+_REQUEST_LINE_RULES = ("C3", "C8")
+
+
+def _in_request_line(line: str, rule: str, start: int) -> bool:
+    # 外すのは C3・C8 だけ。値の始まりが頼まれた道の中で、断った・回した返事か、壊れた頼みか、`?` より前のとき
+    if rule not in _REQUEST_LINE_RULES:
+        return False
+    for access in _ACCESS_LINES:
+        match = access.match(line)
+        if match:
+            break
+    else:
+        return False
+    begin, end = match.span(1)
+    if not begin <= start < end:
+        return False
+    request = match.group(1)
+    if 300 <= int(match.group(2)) <= 499:
+        return True
+    if not _REQUEST.match(request):
+        return True
+    question = request.find("?")
+    return question < 0 or start < begin + question
+
+
+def classify_line(line: str) -> list[tuple[str, str, int, str, bool]]:
     folded = rx.fold(line)
     found = []
     for rule, pattern in _COMPILED:
@@ -113,11 +144,21 @@
             found.append((rule, match.start(group), match.end(group), match.group(group)))
     spans = [(start, end) for _, start, end, _ in found]
     return [
-        (rule, _mask_prefix(line[:start], spans), len(value), _classes(value))
+        (
+            rule,
+            _mask_prefix(line[:start], spans),
+            len(value),
+            _classes(value),
+            _in_request_line(line, rule, start),
+        )
         for rule, start, _, value in found
     ]
 
 
+def scan_line(line: str) -> list[tuple[str, str, int, str]]:
+    return [hit[:4] for hit in classify_line(line)]
+
+
 def load_allowlist(path) -> set[tuple[str, str, int]]:
     allowed = set()
     with open(path, encoding="utf-8") as handle:
@@ -149,15 +190,22 @@
 
     allowed = load_allowlist(args.allowlist)
     counts = collections.Counter()
+    request_line_counts = collections.Counter()
     lines = 0
     for raw in _read_lines(args.files):
         line = raw.removesuffix("\n").removesuffix("\r")
         lines += 1
-        counts.update(scan_line(line))
+        for hit in classify_line(line):
+            if hit[4]:
+                request_line_counts[hit[0]] += 1
+            else:
+                counts[hit[:4]] += 1
 
     sys.stdout.reconfigure(encoding="utf-8")
     order = {rule: index for index, (rule, _) in enumerate(RULES)}
     per_rule = dict.fromkeys(order, 0)
+    for rule, count in request_line_counts.items():
+        per_rule[rule] += count
     not_allowlisted = 0
     print("rule\tprefix_mask\tvalue_len\tclasses\tcount\tallowlisted")
     for key, count in sorted(counts.items(), key=lambda item: (order[item[0][0]], -item[1], item[0])):
@@ -169,6 +217,7 @@
         print(f"{rule}\t{prefix}\t{value_len}\t{classes}\t{count}\t{int(is_allowed)}")
     print(f"# lines={lines}")
     print("# hits " + " ".join(f"{rule}={count}" for rule, count in per_rule.items()))
+    print(f"# request_line_hits={sum(request_line_counts.values())}")
     print(f"# not_allowlisted={not_allowlisted}")
     return 0
 
--- a/monitoring/log-archive/test_count_suspects.py
+++ b/monitoring/log-archive/test_count_suspects.py
@@ -96,6 +96,29 @@
     ("Bearer\u00a0x9y8z7w6v5", {"C2"}),
 ]
 
+LONG = "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789AbCdEf"
+
+REQUEST_LINE_EXCLUDED = [
+    f'1.2.3.4 - - [21/Dec/2026:00:00:00 +0000] "GET /{LONG} HTTP/1.1" 404 146 "-" "x"',
+    f'1.2.3.4 - - [21/Dec/2026:00:00:00 +0000] "GET /x?q={LONG} HTTP/1.1" 301 162 "-" "x"',
+    f'1.2.3.4 - - [21/Dec/2026:00:00:00 +0000] "GET /a/{LONG} HTTP/1.1" 200 1342 "-" "x"',
+    f'1.2.3.4 - - [21/Dec/2026:00:00:00 +0000] "\\x16\\x03{LONG}" 400 150 "-" "-"',
+    '1.2.3.4 - - [21/Dec/2026:00:00:00 +0000] "GET /a1b2c3/pass HTTP/1.1" 404 146 "-" "x"',
+    f'INFO:     10.0.0.5:41234 - "GET /api/v1/x/{LONG} HTTP/1.1" 404 Not Found',
+]
+
+REQUEST_LINE_COUNTED = [
+    (f'1.2.3.4 - - [21/Dec/2026:00:00:00 +0000] "GET /cb?state={LONG} HTTP/1.1" 200 1342 "-" "x"', {"C3"}),
+    (f'INFO:     10.0.0.5:41234 - "GET /api/v1/x?state={LONG} HTTP/1.1" 500 Internal Server Error', {"C3"}),
+    (f"2026-12-21 00:00:00 INFO app: sheet {LONG}", {"C3"}),
+    ('1.2.3.4 - - [21/Dec/2026:00:00:00 +0000] "GET /cb?token=9f8e7d6c5b4a HTTP/1.1" 404 146 "-" "x"', {"C2", "C5"}),
+    (f'1.2.3.4 - - [21/Dec/2026:00:00:00 +0000] "GET /x HTTP/1.1" 404 146 "{LONG}" "x"', {"C3"}),
+]
+
+REQUEST_LINE_COUNTED_TOTAL = 6
+
+DESIGN_MD = os.path.join(HERE, "..", "..", "docs", "handoff", "log-retention-archive", "design.md")
+
 FAKE_VALUES = [
     "Hunter2xyz", "s3cr3tValue", "Zq9xLmN0pQ", "AbCd1234EfGh", "9f8e7d6c5b4a",
     "a1b2c3d4e5f6", "abc123def456ghi", "x9y8z7w6v5", "0123456789abcdef0123",
@@ -155,14 +178,76 @@
         ]
         self.assertFalse(leaked, f"出力に含まれる FAKE_VALUES の番号: {leaked}")
         self.assertEqual(
-            result.stdout.splitlines()[-3:],
+            result.stdout.splitlines()[-4:],
             [
                 "# lines=25",
                 "# hits C1=8 C2=8 C3=2 C4=1 C5=1 C6=2 C7=2 C8=1 C9=1",
+                "# request_line_hits=0",
                 "# not_allowlisted=26",
             ],
         )
 
+    def test_request_line_excluded(self):
+        # design.md §2-2 第 8.1 版: 受付の記録の頼まれた道の中の C3・C8 は外して別に数える
+        bad = []
+        for index, line in enumerate(REQUEST_LINE_EXCLUDED):
+            hits = count_suspects.classify_line(line)
+            if not hits or not all(hit[4] for hit in hits):
+                bad.append(f"excluded[{index}] {[(hit[0], hit[4]) for hit in hits]}")
+        for index, (line, expected) in enumerate(REQUEST_LINE_COUNTED):
+            hits = count_suspects.classify_line(line)
+            counted = {hit[0] for hit in hits if not hit[4]}
+            if counted != expected:
+                bad.append(f"counted[{index}] expected={sorted(expected)} actual={sorted(counted)}")
+        self.assertFalse(bad, "; ".join(bad))
+
+    def test_cli_request_line_hits(self):
+        lines = REQUEST_LINE_EXCLUDED + [line for line, _ in REQUEST_LINE_COUNTED]
+        with tempfile.TemporaryDirectory() as tmp:
+            path = os.path.join(tmp, "allow.tsv")
+            with open(path, "w", encoding="utf-8") as handle:
+                handle.write("# rule\tprefix_mask\tvalue_len\treason\n")
+            result = subprocess.run(
+                [sys.executable, COUNT_PY, "--allowlist", path],
+                input="\n".join(lines),
+                capture_output=True,
+                text=True,
+            )
+        self.assertEqual(result.returncode, 0)
+        tail = result.stdout.splitlines()[-2:]
+        self.assertEqual(
+            tail,
+            [f"# request_line_hits={len(REQUEST_LINE_EXCLUDED)}", f"# not_allowlisted={REQUEST_LINE_COUNTED_TOTAL}"],
+        )
+
+    def test_allowlist_matches_design(self):
+        # allowlist.tsv の中身は design.md §2-2「許可一覧に載せる形」の表と 1 文字ずつ同じ
+        with open(DESIGN_MD, encoding="utf-8") as handle:
+            text = handle.read()
+        header = "| 式 | 前の部分を伏せた形 | 長さ | 鍵ではない理由 |"
+        self.assertEqual(text.count(header), 1)
+        expected = []
+        for row in text.split(header, 1)[1].splitlines()[2:]:
+            if not row.startswith("|"):
+                break
+            cells = row.split(" | ")
+            mask = cells[1]
+            self.assertTrue(mask.startswith("`") and mask.endswith("`"), f"design row {len(expected)}")
+            expected.append((cells[0].removeprefix("| "), mask[1:-1], int(cells[2])))
+        actual = []
+        with open(os.path.join(HERE, "allowlist.tsv"), encoding="utf-8") as handle:
+            for index, raw in enumerate(handle):
+                row = raw.rstrip("\r\n")
+                if not row or row.startswith("#"):
+                    continue
+                columns = row.split("\t")
+                self.assertEqual(len(columns), 4, f"allowlist row {index}")
+                self.assertTrue(columns[3], f"allowlist row {index} reason")
+                actual.append((columns[0], columns[1], int(columns[2])))
+        self.assertEqual(len(expected), 6)
+        self.assertEqual(actual, expected)
+        self.assertEqual(count_suspects.load_allowlist(os.path.join(HERE, "allowlist.tsv")), set(expected))
+
     def test_allowlist_marks_row(self):
         line = ALLOWED[0][0]
         rule, prefix, value_len, _ = count_suspects.scan_line(line)[0]
--- a/monitoring/log-archive/allowlist.tsv
+++ b/monitoring/log-archive/allowlist.tsv
@@ -1 +1,7 @@
 # rule	prefix_mask	value_len	reason
+C3	#:#:#,#: #] # Request: # https:#[#]=#&#[	43	buyback query name (homura.py product_sub_category_product_category_id_eq)
+C5	erge_same_post=#&fresh_only=#&work_code=	19	work_code is the TCG title code, not a secret
+C3	&client_id=#&#_uri=#&scope=#&#=#&code_#=	43	OAuth PKCE code_challenge, public by design
+C5	&client_id=#&#_uri=#&scope=#&#=#&code_#=	43	OAuth PKCE code_challenge, public by design
+C6	#]: # # # # # # #: # # # # # # # offer: 	22	sshd key algorithm name (sk-ssh-ed25519)
+C8	#:#:#:# # #[#]: # # # # # # 	14	sshd peer address after "invalid user password"
```

2. 当てた後に `shasum -a 256 monitoring/log-archive/count_suspects.py monitoring/log-archive/test_count_suspects.py monitoring/log-archive/allowlist.tsv` を流し、上の「根拠」の 3 つの値と一致することを確かめる。

## 確かめること（生出力を報告に全文）

1. `git diff --stat origin/release/log-archive-count-exclude` で、変わったのが上の 3 本だけ。
2. `python3 monitoring/log-archive/test_count_suspects.py -v` で 17 件すべて ok。
3. やることの 2 の SHA-256 が 3 つとも一致。
4. `printf '1.2.3.4 - - [21/Dec/2026:00:00:00 +0000] "GET /AbCdEfGhIjKlMnOpQrStUvWxYz0123456789AbCdEf HTTP/1.1" 404 1 "-" "x"\n' | python3 monitoring/log-archive/count_suspects.py --allowlist monitoring/log-archive/allowlist.tsv` の最後の 2 行が `# request_line_hits=1` と `# not_allowlisted=0`。

## 想定される分岐

- `git apply --check` が失敗したら、知らせの文を全文書いて、何も変えずに NEEDS_DECISION: で止める。
- SHA-256 が合わないときは commit しないで NEEDS_DECISION: で止める。
- 確かめ 2 で落ちる試験があったら、試験名と知らせの文を全文書いて、commit しないで NEEDS_DECISION: で止める。期待値は書き換えない。

## 提出

- 3 本だけを `git add` し、1 つの commit にする。文: `fix(monitoring): count request-line hits separately and add 6 allowlist shapes (K4, K20)`。最後の行に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`。
- `git -C 作業場所のフルパス push -u origin release/log-archive-count-exclude` を単独で流す。PR は作らない。
- 報告の最後の行を DONE・BLOCKED:・NEEDS_DECISION: のどれかにする。

## 停止したとき

- フックや自動判定に止められたら、言い換えて再試行せず、その場で停止する。止まった手順・最後のコマンド・理由の原文を報告し、BLOCKED: で終える。

END OF CARD
