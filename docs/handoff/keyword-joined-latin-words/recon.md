# recon: 検索ワードの英数字の2語を、投稿でつないで書かれても当たりにする

基準: origin/main f3b505192（2026-11-30 fetch 後）。本番の値は読み取り専用の道（ADR-1024）で取得。投稿の原文はこの文書に書かない（社外秘）。

## 1. 既存の ADR の検索

- `git grep -n -i "語の境界\|_value_hits\|word boundary" origin/main -- docs/adr docs/handoff`、`docs/adr/FEATURE-INDEX.md` の「検索・照合」を確認した。
- 関係するもの:
  - docs/adr/ADR-154-tcg-parity02-gas-python-migration.md:90 — 空白なしの日本語を含む検索語と商品名欄が、半角/全角スペースの差だけなら一致候補にする。今回は同じ考え方を英数字の語へ広げる。
  - docs/adr/ADR-1006-product-code-pm5-and-mark-only-matching.md — 品番・マークの照合。今回は触らない。
  - docs/handoff/line-match-short-boundary/design.md — 2文字以下・数字だけの語に語の境界を条件にした（PR-3b #3922）。
  - docs/handoff/prototype-v102-product-first/design.md:63-74 — 試作版 v102 の照合で、品番らしい値（英数字3文字以上）は前後が区切られているときだけ当たりにした（688772d1e）。
- 決まりを変える ADR は無い。今回の変更は検索ワードの照合の局所的な拡張で、上の決まりを崩さない。

## 2. 今の照合の動き（実物）

- backend/app/services/extraction_judgement_svc.py:246-259 `_keyword_matches`: 検索ワードを半角空白で分けた全ての語が `_value_hits` で当たるときだけ当たり。
- backend/app/services/extraction_judgement_svc.py:216-230 `_value_hits`: strict_codes=True なら `_strict_code_hits` を先に見る。
- backend/app/services/extraction_judgement_svc.py:177-202 `_strict_code_pattern`: fold 後の英数字が3文字以上で英字を含む値は、前後が `[a-z0-9]` でないときだけ当たり。
- backend/app/services/extraction_judgement_svc.py:57-59 `_needs_boundary`: 2文字以下・数字だけの値は語の境界が要る。
- strict_codes=True で呼ぶのは次の3か所だけ（v102 の照合）:
  - backend/app/services/gemini_raw_copy_v102_product_first.py:290（name_hit）
  - backend/app/services/gemini_raw_copy_v102_product_first.py:292（keywords）
  - backend/app/services/extraction_judgement_svc.py:395（match_product に strict_codes=True が渡ったとき）
- strict_codes=False の呼び出し（v6・試運転など）: backend/app/services/extraction_judgement_svc.py:371、:395（False のとき）。

## 3. 起きていること（本番の数）

対象: 本番の解析 v102-f_dm、2026-10-28〜11-27。記録: ~/CC報告ファイル-keep/accuracy-20261022/by-volume/s5-iseki/case-unit/notes-gemini/weekly-dm/unmatched-20261130.md

- 商品名が2行に分かれた品 557件のうち、マスタに有るのに当たらない品の 47件は、プレミアムカードコレクションの記念日版の商品。
- 投稿は作品名の英語2語を空白なしで書く。検索ワードは2語の間に空白がある。
- 正規化すると両方同じ文字列になる。外れる理由は、語ごとの判定で作品名の1語目・2語目がそれぞれ前後の区切りを満たさないため（:177-202 の規則）。
- 本番と同じ照合を手元で動かし、状態が記録済みの537件で本番と全件一致することを確かめた（real.csv）。

## 4. 試算（手元・本番の商品と検索ワード・除外ワードを読み取りで使用）

全品 6,449件で、今の照合と「隣り合う2語をつないだ形も試す照合」を並べた。今の照合と本番の一致は 6,346/6,357。

| 試した形 | 変わった品 | 内訳 | 外れた・別の品に替わった・候補が増えた |
|---|---|---|---|
| どの2語でもつなぐ | 65 | 記念日版 48 / 6種入り vol.1 16 / 雑誌付録 1 | 0 |
| 英数字だけの2語をつなぐ | 64 | 記念日版 48 / 6種入り vol.1 16 | 0 |

- 雑誌付録の1件は、作品名と「雑誌」の日本語2語をつないで当たった。投稿に号数が見当たらず、誤った紐づけの疑い。英数字だけに絞ると消える。
- 6種入り vol.1 の16件は、投稿が数字と英単語を空白なしで書く形で、正しい商品。
- 生出力: /tmp/CC報告ファイル/ct/dm/unmatched-1130/sim.out・sim2.out・sim_changes.csv（原文を含むので手元のみ）

## 5. 未確認

- 過去に解析済みの品は、解析をやり直さない限り紐づきは変わらない。やり直すかは別の判断。
- v6・試運転の照合への影響は無い設計（strict_codes=True のときだけ）だが、実装後に試験で確かめる。
