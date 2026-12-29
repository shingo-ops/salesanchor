# 現在地: 抽出ルール設定の画面に残る2つの不具合

調べた元: origin/main `f43fd0243`（2026-12-29）。行番号はこの時点のもの。

## 1. 「価格と数量の並び」の選択欄が保存されない

- 選択欄は `frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx:868-882`。選んだ値は `form.extraction_order_pattern` に入る。
- 保存は `frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx:407-432`。同じ名前の欄に `form` の値を使わず、上の「フォーマット設定」で並べた `formatTokens` を送る（415行目）。選択欄で選んだ値は捨てられる。
- 開いた時の復元も `formatTokens` 側だけ（同ファイル325-340行目）。
- つまり1つの DB の欄に入力口が2つあり、働くのは「フォーマット設定」だけ。
- `Select` を使うのはこの1か所。「フォーマット設定」は `SelectControl` を使う（593・709行目）。
- 文言 `orderPattern`・`orderPriceAtQty`・`orderQtyAtPrice`・`orderUnset`（`frontend/src/locales/ja.json:6584-6587`・`frontend/src/locales/en.json:6584-6587`）を使うのもこの選択欄だけ（`git grep` で確認）。

本番の DB（2026-12-29 18:53 JST ごろ・読むだけ）の並びの欄:

| 中身 | 件数 |
|---|---|
| 設定なし | 226 |
| 「フォーマット設定」の形 | 115 |
| 旧い選択欄の値 | 2 |
| その他の文字 | 4 |

旧い形の計6件は、今の解析では読めず働いていない（`backend/app/services/extraction_judgement_svc.py:574`）。画面で保存すると、今でも空か新しい形に置き換わる。

## 2. 一覧に戻っても「設定済み／未設定」が古い

- 一覧を取る `fetchList`（`frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx:154-169`）は、画面を開いた時の1回だけ呼ばれる（171-175行目）。
- 戻る処理 `handleBack`（310-320行目）は取り直さない。一覧と詳細は同じ部品の中なので、戻っても開き直しにならない。
- 判定に効く書き込みは4つ: 保存（407行目）、リンクの削除（239行目）・追加（248行目）・新しく作って追加（265行目）。リンクの3つは「保存」を押さなくても、その場で DB に入る。

## 3. 既にある決まりと仕組み

- ADR-1054: 画面が取ったデータは共通の置き場（`frontend/src/lib/query/apiQuery.ts`）で持つ。書き込みが成功したら画面が同じ取り直しを呼ぶ。取り直し中は中身を消さず、小さい `Spinner` を出す。例外なし。この画面はまだ載っていない。
- 見本の画面: `frontend/src/pages/archives/ArchivesPage.tsx`、見出しの無い部品での印の出し方 `frontend/src/pages/admin/DiscordWebhookChannelsSection.tsx:83,119`。
- 見張り: `frontend/scripts/loading-clear-baseline.json:43` でこの画面は 2（一覧と詳細）。減らした時は表も減らす決まり。
- 取り直しは、途中の要求があれば取り消して新しく始める（TanStack Query v5 の `invalidateQueries`。`cancelRefetch` の既定が true。公式資料で確認）。遅れて届いた古い返事で上書きされない。
- 関係する ADR: ADR-1054（取り方）、ADR-027（文言）、ADR-144（金型）。
- 一覧の API は `backend/app/routers/super_admin_suppliers.py:647-703`。直す所は無い。
