# 振込先フォームの読み込み先を明示する設計

recon: `docs/handoff/fix-payment-method-form-import/recon.md`

対象ADR: ADR-1061（会社情報画面の振込先）・ADR-1079（振込先データの正本と版管理）。本便は両ADRが定めるDB/API/保存値を変えず、画面モジュールの解決だけを正す。

## 決定

`frontend/src/pages/admin/PaymentMethodList.tsx` の画面部品のimportを `frontend/src/pages/admin/PaymentMethodForm.tsx` まで明示する。

このリポジトリの `frontend/tsconfig.json` は `allowImportingTsExtensions: true` であり、明示importを許可している。入力欄の実装は `frontend/src/pages/admin/PaymentMethodForm.tsx` のまま、型・変換は `frontend/src/pages/admin/paymentMethodForm.ts` のままにする。D14で決められた責務分離を変えない。

## 区分と期待値・実際の挙動（ADR-1015 A）

区分: A（PO の判断を待つ）。触るのは `frontend/src/` の1ファイルと本便の `docs/handoff/` だけだが、ファイル名 `frontend/src/pages/admin/PaymentMethodList.tsx` に payment の語を含むため、ADR-1015:18 により B-1 より先に A に当たる（同 ADR:14「上から順に判定」）。下の期待値と実際の挙動は B-1 の書式で書いたが、区分は A として KGI と設計の PO 承認を取る。

期待値（正本）:
- ADR-1061 `docs/adr/ADR-1061-viewer-contract-stage-and-invoicing.md:21`（What 6）引用:「振込先は同じスキーマに、一覧の表 tenant_invoice_payment_methods と、種類ごとの詳細の表（銀行 tenant_invoice_payment_bank・Wise tenant_invoice_payment_wise）を1対1で置く」。
- 画面の責務は実装指示 `docs/handoff/viewer-contract-stage/card-2-2c3.md:31`（D14）引用:「paymentMethodForm.ts（型・空の形・行⇔入力の変換・送る形・422 の欄の理由→文言キー）、PaymentMethodForm.tsx（Modal の中の欄）」。

実際の挙動: macOS で Vite 開発サーバーを起動すると、`frontend/src/pages/admin/PaymentMethodList.tsx:20`（origin/main）の `./PaymentMethodForm` が `frontend/src/pages/admin/paymentMethodForm.ts` に解決され、`SyntaxError: ... does not provide an export named 'PaymentMethodForm'` でアプリ全体の起動が止まる（recon.md「発生条件と根因」）。

## なぜこの変更だけか

ファイル名の変更は、型・変換を読む既存3箇所（入力欄、一覧、単体試験）に影響する。一方、読み込み先を明示すれば、衝突する解決候補をなくし、画面部品の責務・型・変換・DBの正本を変えずに根因を除ける。

## 受入基準

| 基準 | 検証方法 |
| --- | --- |
| 入力欄は画面部品を読む | `frontend/src/pages/admin/PaymentMethodList.tsx` が `frontend/src/pages/admin/PaymentMethodForm.tsx` をimportすることを確認する。 |
| 型・変換は従来どおり | `npx vitest run src/pages/admin/paymentMethodForm.test.ts` が通る。 |
| アプリ起動時のexportエラーがない | Viteで画面を起動し、`/management-center/staff` を開く。 |
| メニュー機能を妨げない | ブロックされていた管理センターのメニューE2Eを、メニューPRで再実行して通す。 |
| 配布用ビルドで検出可能 | `npm run build` が通る。 |

## 変更しないこと

保存先を増やさず、DB/APIへの変更、ハードコード、UI部品やデザイントークンへの変更を行わない。よってSSOTと既存デザインシステムへの影響はない。

## 外部・過去事例の参照と我々への応用

外部の事例は採用しない。根因と解決可能な設定は、このリポジトリの `frontend/tsconfig.json:9-10`、元の実装指示 `docs/handoff/viewer-contract-stage/card-2-2c3.md:31`、および実際のViteエラーで確認できるためである。本便では、責務を再設計・改名せず、許可済みの明示importでOS依存の候補選択だけを排除する。

## 維持の仕組み

守り手: `npm run build` がTypeScriptとViteのモジュール解決を毎回検証する。`frontend/src/pages/admin/paymentMethodForm.test.ts` は型・変換の責務が変わらないことを検証する。管理センターのPRでは管理センターのメニューE2Eを再実行し、アプリの起動経路まで検証する。
