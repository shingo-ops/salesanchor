# 調査記録: 抽出ルール設定の「設定済み／未設定」と欄の説明が、今の解析と合っていない

- 調査日: 2026-12-29。基準: origin/main `2e0f0aafb`。仕入元の名前と設定の中身は書かない。
- 設計: `docs/handoff/supplier-rule-usage/design.md`

## 事実

### 1. 今の画面

1. 「設定済み」は、元からある6欄のどれかが NULL でないこと（`backend/app/routers/super_admin_suppliers.py:674`〜`backend/app/routers/super_admin_suppliers.py:681`）。新しい2欄と、区切り記号のリンクは見ていない。
2. 新しい2欄の説明は「本番の解析には使われません。」（`frontend/src/locales/ja.json:6641`・`frontend/src/locales/ja.json:6643`。英語も同じ位置）。
3. ほかの欄には、使われないことの説明が無い。

### 2. 今の本番の解析（v102）が読むもの

本番の解析の版は `docker-compose.yml:255`（既定 v102）。直近30日の解析の記録も v102 だけ（2026-12-29 の読み取り）。

| 設定 | 働き | 根拠 |
|---|---|---|
| 書き方の当てはめ・間違えやすい形 | AI への指示に入る | `backend/app/services/gemini_raw_copy_v8.py:112` |
| 区切り記号のリンク（リンクも記号も有効なもの） | AI への指示に入る。原文にその記号を残す | `backend/app/services/gemini_raw_copy_v8.py:75`・`backend/app/tasks/tcg_extraction.py:299` |
| 価格と数量の並び | AI には渡らない。値も変えない。読んだ価格・数量と原文の食い違いを見つける点検に使う | `backend/app/services/extraction_judgement_svc.py:573`・`backend/app/services/gemini_raw_copy_v101.py:955` |
| 抽出指示・例文・発送日・価格の形・数量の形・状態の形 | 使われない（外してから渡す） | `backend/app/services/line_analysis_v102_svc.py:112`・`backend/app/services/line_analysis_v102_svc.py:202` |
| デフォルト単位 | 使われない | `backend/app/services/gemini_raw_copy_v8.py:93` |
| ステータス判定のリンク | 使われない | `backend/app/services/gemini_raw_copy_v8.py:100` |

- 並びは、価格と数量の両方が入っている時だけ向きが読める（`backend/app/services/extraction_judgement_svc.py:573`）。
- 点検の印が付いた件（直近30日。2026-12-29 の読み取り）: 並びが読める仕入元で 59,350件中88件。読めない仕入元で 7,194件中1件。88件の全部が並びのおかげとは言えない。

### 3. 本番の数（有効な共用の仕入元 299件。2026-12-29 07:23 JST）

| 新しい2欄 | 読める並び | 有効な区切り記号 | 今の表示 | 件数 |
|---|---|---|---|---|
| なし | なし | なし | 未設定 | 85 |
| なし | なし | なし | 設定済み | 61 |
| なし | なし | あり | 設定済み | 39 |
| なし | あり | なし | 設定済み | 16 |
| なし | あり | あり | 設定済み | 79 |
| あり | あり | なし | 設定済み | 4 |
| あり | あり | あり | 設定済み | 15 |

- 今の表示: 設定済み214・未設定85。
- 今の解析で働く設定が1つでもある仕入元: 153。1つも無い仕入元: 146。
- ずれているのは、「設定済み」と出るのに何も働かない61件。逆向きのずれは0件。

### 4. 影響範囲

- 一覧の API を使う画面は `frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx` だけ。`frontend/src/pages/super-admin/AnalysisRulesPage.tsx:177` はこの画面を埋め込む。
- 画面の詳細の型は手書き（`frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx:33`）。
- 開いている PR で同じファイルを触るのは #4983（文言ファイル）だけ。
- backend のコンテナには `LINE_ANALYSIS_ENGINE` が無い（`docker-compose.yml:255` は celery-worker だけ）。API は、今どの版で動いているかを知らない。

### 5. 見つけたが、この設計では変えないもの

- 詳細設定の「価格と数量の並び」の選択欄は、保存に使われない。保存に使うのは上の「フォーマット設定」だけ（`handleSave`）。
- 保存して一覧へ戻っても、一覧は読み直さない（`handleBack`）。

## 既存の決定

- `docs/adr/` と `docs/adr/FEATURE-INDEX.md` を「extraction_order_pattern」「extraction_layout_rules」「仕入元ルール」「抽出ルール」「LINE解析」で探した。この判定を決めた ADR は無い。
- 新しい2欄だけを読むと決めた記録: `docs/specs/line-analysis-tuning/README.md` §2、`docs/handoff/gemini-new-system-supplier-rules/design.md`。
- 関係する決定: ADR-027（文言）、ADR-144（画面の部品）、ADR-067（デザイントークン）。
