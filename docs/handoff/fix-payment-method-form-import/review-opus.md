# Opus 審査記録（振込先フォームの読み込み先を明示する）

判定: APPROVE（設計の中身）。区分 A の KGI と設計は 2026-12-22 に PO が承認した（design.md「PO 承認」節）

審査者: Claude Opus（設計担当・PO の GO 委任に基づく）

審査日: 2026-12-22 JST

区分: A（ADR-1015:18。ファイル名に payment を含む。最初の記録では B-1 としたが、マージ前の審査役の指摘で直した）

## 確かめたこと（すべて本ブランチの実物で確認）

| 項目 | 根拠 | 結果 |
| --- | --- | --- |
| 期待値の正本が実在する | `docs/adr/ADR-1061-viewer-contract-stage-and-invoicing.md:21`、`docs/handoff/viewer-contract-stage/card-2-2c3.md:31` | ○ 引用文と一致 |
| 画面部品と型・変換は別ファイルのまま | `frontend/src/pages/admin/` に `PaymentMethodForm.tsx` と `paymentMethodForm.ts` の2つだけ | ○ 改名・統合なし |
| 拡張子付き import が許可されている | `frontend/tsconfig.json:10` `"allowImportingTsExtensions": true` | ○ |
| 型・変換の import は変えていない | `frontend/src/pages/admin/PaymentMethodList.tsx:35`、`frontend/src/pages/admin/PaymentMethodForm.tsx:19`、`frontend/src/pages/admin/paymentMethodForm.test.ts:9` は `./paymentMethodForm` のまま | ○ |
| DB・API・権限・i18n・トークン・金型に触れない | `git diff origin/main...HEAD --stat` は画面1ファイルと本便の docs のみ | ○ |
| データの置き場所を増やさない | `docs/adr/ADR-1079-payment-method-versions.md:20`（請求書は payment_method_id だけを持つ）を変えない | ○ |

## 未解決事項

なし。メニュー画面の E2E での起動確認は、後続の管理センターのメニュー PR で行う（design.md 受入基準）。
