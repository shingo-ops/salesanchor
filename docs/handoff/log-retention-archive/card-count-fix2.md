# 実装カード 便1b の前 直し2: 前の部分の伏せ方を「名前だけ残す」に変える

- 親: `docs/handoff/log-retention-archive/design.md`（正）§2-2 の「前の部分を伏せた形」（第 7.3 版）。前のカードは `docs/handoff/log-retention-archive/card-count-fix1.md`。
- 状態: PO 実装承認済み（2026-12-28「1」。同じ日に「このまま伏せ字の作業まで進める」で「1」）。担当はクラウドの Sonnet。PR・審査・GO 記録・マージは Opus が行う。
- 読んだ節: docs/handoff/design-partner-card-ops/guards/00-common.md・guards/03-file.md・guards/04-worktree.md・guards/10-executor.md。
- 最初に「受領確認: 記録の保管 便1b の前 直し2」と報告する。報告の冒頭に「本報告はカード 記録の保管 便1b の前 直し2 の実行結果である」と書く。
- 本カードの許可・禁止は過去便の禁止条項をすべて上書きする。1便1目的（2 回目のマージ前の審査の 1 件を直す）。

## なぜ（2 回目のマージ前の審査の結果。2026-12-28）

- 第 7.2 版の段2は `=` `:` のすぐ後ろしか見ない。そのため次の形で、前の部分に値が残る: 区切りの後に空白や引用符が入る形（`id: 値`・Python や JSON の辞書・`sid = 値`）、`pw=/値`、C9 の後ろの値、短い `Bearer` の値。第 7.3 版で「名前の形の語だけ残し、ほかの語は `#`」に変えた。

## 根拠（Opus が確かめた事実。2026-12-28）

- 下の差分を当てた写しを Opus が手元の Python で流した。試験 14 件 ok（今の 13 件は期待値を変えずに ok、新しい 1 件も ok）。
- 2 回目の審査の 19 形と Opus が足した 8 形の 27 形で、前の部分に値が出た行は 0 行。試験の見本と合わせた 110 行で、当たる式の番号は今の版と全部同じ。
- 5000 語の長い 1 行でも 0.014 秒。
- 差分を当てた後の 2 本の SHA-256: `count_suspects.py` は f1c9ff6ca15f09d95ca9f0dd4ab38eb9964d8999357a2634db4452f423caa0ca、`test_count_suspects.py` は e57c596c7b845b06feac53b91930c3d94dc38579cde72cd2acb49e4bbcb8e52a。

## 触るファイル（これ以外は 1 文字も変えない）

- `monitoring/log-archive/count_suspects.py`
- `monitoring/log-archive/test_count_suspects.py`

## やること

0. 場所: 依頼文のとおり、`release/log-archive-count-suspects` の作業場所を `git switch -C release/log-archive-count-suspects origin/release/log-archive-count-suspects` で用意する（merge はしない）。

1. 次の差分を、作業場所の一番上で `fix2.patch` という名前の一時ファイルに書き（リポジトリの外、たとえば /tmp に置く）、`git apply --check` の後に `git apply` で当てる。手で書き写さない。

```diff
diff --git a/monitoring/log-archive/count_suspects.py b/monitoring/log-archive/count_suspects.py
index 720ffa0c5..239cdab6d 100644
--- a/monitoring/log-archive/count_suspects.py
+++ b/monitoring/log-archive/count_suspects.py
@@ -49,13 +49,31 @@ RULES = [
 ]
 
 _COMPILED = [(rule, rx.go_compat(pattern)) for rule, pattern in RULES]
-_AFTER_DELIM = re.compile(r'''([:=])(?!/)[^\t\n\f\r "',&}<>#]+''')
 _LONG_ALNUM = re.compile(r"[A-Za-z0-9]{8,}")
 _CONTROL = re.compile(r"[\x00-\x1f\x7f]")
+_TOKEN = re.compile(r'''[^\t\n\f\r :="'{}\[\](),;&<>#]+''')
+_KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]{0,31}")
+_KEY_BEFORE = "\t\n\f\r {([,;&\"'"
+_KEY_AFTER = re.compile(r'''[ "']*[:=]''')
+
+
+def _mask_tokens(text: str) -> str:
+    # design.md §2-2 第 7.3 版の段②: 名前の形で前が区切りの始まり、後ろが : か = の語だけ残し、ほかの語は # にする
+    def repl(match):
+        token = match.group(0)
+        if (
+            _KEY.fullmatch(token)
+            and (match.start() == 0 or text[match.start() - 1] in _KEY_BEFORE)
+            and _KEY_AFTER.match(text, match.end())
+        ):
+            return token
+        return "#"
+
+    return _TOKEN.sub(repl, text)
 
 
 def _mask_prefix(prefix: str, spans) -> str:
-    # design.md §2-2 第 7.2 版の 4 段: 当てた値の範囲 → 区切りの後ろ → 8 文字以上の英数字 → 後ろ 40 文字と制御文字
+    # design.md §2-2 第 7.3 版の 4 段: 当てた値の範囲 → 名前でない語 → 8 文字以上の英数字 → 後ろ 40 文字と制御文字
     covered = [False] * len(prefix)
     for start, end in spans:
         for index in range(max(start, 0), min(end, len(prefix))):
@@ -70,7 +88,7 @@ def _mask_prefix(prefix: str, spans) -> str:
         else:
             parts.append(prefix[index])
             index += 1
-    masked = _AFTER_DELIM.sub(r"\1#", "".join(parts))
+    masked = _mask_tokens("".join(parts))
     masked = _LONG_ALNUM.sub("#", masked)[-40:]
     return _CONTROL.sub("?", masked)
 
diff --git a/monitoring/log-archive/test_count_suspects.py b/monitoring/log-archive/test_count_suspects.py
index 4bb74be7c..686c14111 100644
--- a/monitoring/log-archive/test_count_suspects.py
+++ b/monitoring/log-archive/test_count_suspects.py
@@ -202,6 +202,25 @@ class CountSuspectsTest(unittest.TestCase):
         for index, (line, expected) in enumerate(cases):
             self.assertEqual(count_suspects.scan_line(line), expected, f"case[{index}]")
 
+    def test_prefix_mask_no_value_leak(self):
+        # design.md §2-2 第 7.3 版: 区切りの後の空白・引用符、=/、C9 の後ろ、短い Bearer の値も前の部分に残さない
+        cases = [
+            ("id: ab12 password=Hunter2xyz", [("C1", "id: # #=", 10, "ad")]),
+            ("{'sid': 'q/1z', 'password': 'Hunter2xyz'}", [("C1", "{'sid': '#', '#': '", 10, "ad")]),
+            ('{"sid": "q/1z", "password": "Hunter2xyz"}', [("C1", '{"sid": "#", "#": "', 10, "ad")]),
+            ("sid = q/1z password=Hunter2xyz", [("C1", "sid = # #=", 10, "ad")]),
+            ("pw=/a1b2 password=Hunter2xyz", [("C1", "pw=# #=", 10, "ad")]),
+            (
+                "(b'cookie', b'q/1z') password=Hunter2xyz",
+                [("C1", "(##') #=", 10, "ad"), ("C9", "(", 13, "as")],
+            ),
+            ("Bearer ab/12+c password=Hunter2xyz", [("C1", "# # #=", 10, "ad")]),
+            ("pw=ab#12 password=Hunter2xyz", [("C1", "pw=### #=", 10, "ad")]),
+            ("pw=ab,c1 password=Hunter2xyz", [("C1", "pw=#,# #=", 10, "ad")]),
+        ]
+        for index, (line, expected) in enumerate(cases):
+            self.assertEqual(count_suspects.scan_line(line), expected, f"case[{index}]")
+
     def test_go_compat_space(self):
         single = rx.go_compat(r"a\sb")
         for index, text in enumerate(["a b", "a\tb"]):
```

2. 当てた後に `shasum -a 256 monitoring/log-archive/count_suspects.py monitoring/log-archive/test_count_suspects.py` を流し、上の「根拠」の 2 つの値と一致することを確かめる。

## 確かめること（生出力を報告に全文）

1. `git diff --stat origin/release/log-archive-count-suspects` で、変わったのが上の 2 本だけ。
2. `python3 monitoring/log-archive/test_count_suspects.py -v` で 14 件すべて ok。
3. やることの 2 の SHA-256 が 2 つとも一致。
4. `printf 'id: ab12 password=Hunter2xyz\n' | python3 monitoring/log-archive/count_suspects.py` の出力に `ab12` と `Hunter2xyz` が無い。

## 想定される分岐

- `git apply --check` が失敗したら、知らせの文を全文書いて、何も変えずに NEEDS_DECISION: で止める。
- SHA-256 が合わないときは commit しないで NEEDS_DECISION: で止める。
- 確かめ 2 で落ちる試験があったら、試験名と知らせの文を全文書いて、commit しないで NEEDS_DECISION: で止める。期待値は書き換えない。

## 提出

- 2 本だけを `git add` し、1 つの commit にする。文: `fix(monitoring): keep only key-like words in suspect counter prefix mask (K20)`。最後の行に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`。
- `git -C 作業場所のフルパス push -u origin release/log-archive-count-suspects` を単独で流す。PR は作らない。
- 報告の最後の行を DONE・BLOCKED:・NEEDS_DECISION: のどれかにする。

## 停止したとき

- フックや自動判定に止められたら、言い換えて再試行せず、その場で停止する。止まった手順・最後のコマンド・理由の原文を報告し、BLOCKED: で終える。

END OF CARD
