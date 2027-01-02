# recon: 見積・請求書を作る画面の「重さ」を人が入れられるようにする

起点: origin/main `26baabc51`（2027-01-02 に読んだ）。読んだ人: Opus。

## 1. 今の動き（観測した事実）
- 重さの列は文字を出すだけで、打つ欄が無い。見積と請求書は同じ表の部品を使う（`frontend/src/pages/quote-create/LineItemsTable.tsx:188`）。
- 重さの初めの値は、候補を選んだ時に商品の登録値から入る。状態が "Case" ならケースの重さ、ほかは BOX の重さ（`frontend/src/pages/quote-create/lineItems.ts:87`・`frontend/src/pages/quote-create/lineItems.ts:130`）。
- 登録が無い商品は「未登録」と出て、作成を止める（`frontend/src/pages/quote-create/lineItems.ts:242`）。
- 総重量は 重さ×数量 の和で、自動で計算される（`frontend/src/pages/quote-create/lineItems.ts:259`）。
- 候補を選び直すと行を空から作り直す（`frontend/src/pages/quote-create/lineItems.ts:119`）。仕入元の追加・数の変更は重さに触れない（`frontend/src/pages/quote-create/LineItemSources.tsx:150`）。
- 見積の画面の送料の枠は、枠の部品が最初に描かれた時の重さを覚え、その後の総重量に追従しない（`frontend/src/components/FedExRateModal.tsx:125`）。見積の画面はこの枠を閉じていても描いている（`frontend/src/pages/quote-create/QuoteCreatePage.tsx:182`）。したがって、枠の重さは画面を開いた時の 0 のままになる。
- 請求書の送料の見積もりは総重量の変化に追従する（`frontend/src/pages/invoice-create/InvoiceCreatePage.tsx:101`）。

## 2. 保存の道（変えなくてよいことの根拠）
- 受け口は 0 以上・全体10けた・小数3けたの重さを受ける（`backend/app/schemas/quote.py:38`・`backend/app/schemas/invoice.py:40`）。商品の登録値と照らし合わせて断る処理は無い。
- 見積から請求書への写しは、見積の行の重さをそのまま写す（`backend/app/routers/invoices.py:650`）。
- 請求書から注文への写しも、請求書の行の重さを写す（`backend/app/services/order_flow.py:257`）。

## 3. 数（本番・読み取りだけ・2026-12-31）
- 在庫のある商品と状態の組のうち、重さの登録が無いもの: CASE 以外は 451 のうち 299、CASE は 186 のうち 127。

## 4. 前の決まりと ADR
- 前の設計は「重さは読むだけ」「未登録なら発行を止める」と決めていた（`docs/handoff/invoice-create-portfolio/design-v2.md:111`・`docs/handoff/invoice-create-portfolio/design-v2.md:218`・`docs/handoff/invoice-create-portfolio/design-v2.md:226`）。
- ADR-1028: 商品の重さの正は荷姿の表で、出典の決まりがある。ADR-027: 画面の文は2か国語の辞書から出す。ADR-067・ADR-144: 見た目と部品は金型を使う。
- 「明細の重さを手で打つ」ことを禁じる ADR は無い（docs/adr を「重さ」「明細」「weight」で探した）。

## 5. 今の決まりを固定している試験
- `frontend/src/pages/invoice-create/InvoiceCreatePage.test.tsx:305`（重さに打つ欄が無い）・`frontend/src/pages/invoice-create/InvoiceCreatePage.test.tsx:369`（未登録なら作成しない）
- `frontend/src/components/CommerceSubmitButtonMigration.test.tsx:144`（重さは文字）
- `frontend/src/pages/quote-create/lineItems.test.ts:176`（重さ無しの行の状態）
