# 現在地: フォーマット設定の選択欄が、保存されている並びと違う文字を出す

調べた元: origin/main `ac7202c76`（2026-12-30）と、本番の画面・DB の読み取り（2026-12-31）。

## 1. 起きていること

本番の画面で仕入元を1つ開いて見つけた。保存されている並びは8つで、そのうち3つが選択肢に無い文字（区切りの記号・数字・単位の字）だった。選択欄では、この3か所が「数量」と出ていた。すぐ下のプレビューは正しい。

- 選択欄: `frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx:523-530`。値は保存された文字、選択肢は `tokenOptions`（同じファイルの `:416-430`、13個の固定）。
- 選択肢の中に値と同じ物が無い時、部品（`frontend/src/components/Select.tsx`）はブラウザの既定どおり先頭の選択肢を見せる。先頭が「数量」。

## 2. 広さ（本番の DB を読み取りだけで数えた）

- 並びを設定した有効な仕入元の約3分の1が、13個に無い文字を1つ以上持つ。
- 並びは全部 JSON の配列で、中身は全部文字列。空文字は無い。
- 13個に無い文字の中には「数量」という文字そのものもある。並びの「数量」（数の場所）とは別の意味である。

## 3. 影響

- 保存: 触らずに保存すると、元の並びがそのまま送られる（`handleSave` の `JSON.stringify(formatTokens)`）。今ある試験 K2 も固定している。
- 解析: `backend/app/services/extraction_judgement_svc.py` の `order_from_pattern` は、保存された並びの `price` と `quantity` の前後だけを読む。画面の表示は使わない。
- 人: 同じ要素がいくつも並んで見えるので、消したり選び直したりするおそれがある。起きた記録は確かめていない。

## 4. 決まり

- ADR-144（金型の `SelectControl` を使う）、ADR-027（ja・en 同じキー）。
- 使える文字を増やす・減らす決まりは見つからない（`docs/adr`・`docs/specs` を `extraction_order_pattern`・`supplierExtractionRules` で検索）。
