# 実装カード 便1b の前 直し4: 外した当たりも `# hits` に入ることと、外れる式の番号を試験で確かめる

- 親: `docs/handoff/log-retention-archive/design.md`（正）§2-2・K20 (a)(d)・§10「第 8.1 版のマージ前の審査」。前のカードは `docs/handoff/log-retention-archive/card-count-fix3.md`。
- 状態: PO 実装承認済み（2026-12-29「1」: 攻撃の行を知らせの数から外す。この直しはその試験の抜けを埋めるだけ）。担当はクラウドの Sonnet。PR・審査・GO 記録・マージは Opus が行う。
- 読んだ節: docs/handoff/design-partner-card-ops/guards/00-common.md・guards/03-file.md・guards/04-worktree.md・guards/10-executor.md。
- 最初に「受領確認: 記録の保管 便1b の前 直し4」と報告する。報告の冒頭に「本報告はカード 記録の保管 便1b の前 直し4 の実行結果である」と書く。
- 本カードの許可・禁止は過去便の禁止条項をすべて上書きする。1便1目的（試験を K20 (a)(d) に合わせる）。

## なぜ（2026-12-29）

- マージ前の審査役が、K20 (d)「外した当たりも `# hits` の式ごとの数に入れる」を確かめる試験が無いと指摘した。道具の足す 2 行を消しても、今の 17 件は ok のままだった。
- あわせて、外す見本 6 行の試験が式の番号まで見ていない（低）。

## 根拠（Opus が確かめた事実。2026-12-29）

- 下の差分を当てた写しを Opus が手元の Python で流した。試験 17 件 ok。
- 同じ写しで、道具の `for rule, count in request_line_counts.items():` とその次の 1 行を消すと、試験が 1 件落ちた（FAILED (failures=1)）。
- `git apply --check` は今の枝の先頭 `b58406e48` で通った。
- 差分を当てる前と後の `test_count_suspects.py` の SHA-256:
  - 前: 3c75f19ac38c81c3f5299e8d13bcf7e7a2ba199adb63d60cf7b729d2ffcf3a30
  - 後: 48cc7edcc4ca77c2274baedb8c952afdad89091bd2668dfe2bb36819a762e0ec

## 触るファイル（これ以外は 1 文字も変えない）

- `monitoring/log-archive/test_count_suspects.py`

## やること

0. 場所: 依頼文のとおり、`release/log-archive-count-exclude` の作業場所を `git switch -C release/log-archive-count-exclude origin/release/log-archive-count-exclude` で用意する（merge はしない）。

1. 次の差分を、作業場所の一番上で `fix4.patch` という名前の一時ファイルに書き（リポジトリの外、たとえば /tmp に置く）、`git apply --check` の後に `git apply` で当てる。手で書き写さない。

```diff
--- a/monitoring/log-archive/test_count_suspects.py
+++ b/monitoring/log-archive/test_count_suspects.py
@@ -107,6 +107,9 @@
     f'INFO:     10.0.0.5:41234 - "GET /api/v1/x/{LONG} HTTP/1.1" 404 Not Found',
 ]
 
+# 上の 6 行それぞれで当たって外れる式（design.md K20 (a)。`/pass` の行だけ C8）
+REQUEST_LINE_EXCLUDED_RULES = [{"C3"}, {"C3"}, {"C3"}, {"C3"}, {"C8"}, {"C3"}]
+
 REQUEST_LINE_COUNTED = [
     (f'1.2.3.4 - - [21/Dec/2026:00:00:00 +0000] "GET /cb?state={LONG} HTTP/1.1" 200 1342 "-" "x"', {"C3"}),
     (f'INFO:     10.0.0.5:41234 - "GET /api/v1/x?state={LONG} HTTP/1.1" 500 Internal Server Error', {"C3"}),
@@ -192,7 +195,7 @@
         bad = []
         for index, line in enumerate(REQUEST_LINE_EXCLUDED):
             hits = count_suspects.classify_line(line)
-            if not hits or not all(hit[4] for hit in hits):
+            if {hit[0] for hit in hits} != REQUEST_LINE_EXCLUDED_RULES[index] or not all(hit[4] for hit in hits):
                 bad.append(f"excluded[{index}] {[(hit[0], hit[4]) for hit in hits]}")
         for index, (line, expected) in enumerate(REQUEST_LINE_COUNTED):
             hits = count_suspects.classify_line(line)
@@ -214,10 +217,16 @@
                 text=True,
             )
         self.assertEqual(result.returncode, 0)
-        tail = result.stdout.splitlines()[-2:]
+        # 外した当たりも `# hits` の式ごとの数には入れる（design.md §2-2・K20 (d)）
+        tail = result.stdout.splitlines()[-4:]
         self.assertEqual(
             tail,
-            [f"# request_line_hits={len(REQUEST_LINE_EXCLUDED)}", f"# not_allowlisted={REQUEST_LINE_COUNTED_TOTAL}"],
+            [
+                f"# lines={len(lines)}",
+                "# hits C1=0 C2=1 C3=9 C4=0 C5=1 C6=0 C7=0 C8=1 C9=0",
+                f"# request_line_hits={len(REQUEST_LINE_EXCLUDED)}",
+                f"# not_allowlisted={REQUEST_LINE_COUNTED_TOTAL}",
+            ],
         )
 
     def test_allowlist_matches_design(self):
```

2. `shasum -a 256 monitoring/log-archive/test_count_suspects.py` が `48cc7edcc4ca77c2274baedb8c952afdad89091bd2668dfe2bb36819a762e0ec`。

## 確かめること（生出力を報告に全文）

1. `git diff --stat origin/release/log-archive-count-exclude` で、変わったのが上の 1 本だけ。
2. `python3 monitoring/log-archive/test_count_suspects.py -v` で 17 件すべて ok。
3. やることの 2 の SHA-256 が一致。

## 想定される分岐

- `git apply --check` が失敗したら、知らせの文を全文書いて、何も変えずに NEEDS_DECISION: で止める。
- SHA-256 が合わないときは commit しないで NEEDS_DECISION: で止める。
- 確かめ 2 で落ちる試験があったら、試験名と知らせの文を全文書いて、commit しないで NEEDS_DECISION: で止める。期待値は書き換えない。

## 提出

- 1 本だけを `git add` し、1 つの commit にする。文: `test(monitoring): check excluded hits stay in per-rule totals and their rule ids (K20)`。最後の行に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`。
- `git -C 作業場所のフルパス push -u origin release/log-archive-count-exclude` を単独で流す。PR は作らない。
- 報告の最後の行を DONE・BLOCKED:・NEEDS_DECISION: のどれかにする。

## 停止したとき

- フックや自動判定に止められたら、言い換えて再試行せず、その場で停止する。止まった手順・最後のコマンド・理由の原文を報告し、BLOCKED: で終える。

END OF CARD
