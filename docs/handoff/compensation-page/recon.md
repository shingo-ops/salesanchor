# 報酬ページの統合と粗利の定義そろえ — 現在地（recon）

この文書は何か（1行）: 報酬の計算・粗利の計算・画面が、いまどこにどう作られているかを実物の行で示す。

子文書: [design.md](./design.md)
仕様書: [報酬](../../specs/management-center/compensation/README.md)
実測した版: origin/main `0a16e5b04f07c5ce0ab65c25e9be44b02a77a20f`（2027-01-01）。本番DBは tenant_001 だけを読み取り（2027-01-01 03:57 JST）。

## 1. 全体像

- 請求書の発行で注文ができ、入金→仕入れ→発送と進む。状態を変えるのは `backend/app/services/order_flow.py` だけ（`backend/app/services/order_flow.py:238`、`backend/app/services/order_flow.py:41`）。
- 粗利は `backend/app/services/order_sales.py` の `build_order_sale` が決める（`backend/app/services/order_sales.py:171`、決まりの文は `backend/app/services/order_sales.py:9`）。
- 報酬は注文×役の行 `order_commissions` に人と額を書く（`backend/app/services/tenant.py:2117`）。額は人が「再計算」を押した時だけ変わる（`backend/app/routers/order_commissions.py:425`）。
- 本番の tenant_001: 注文4件・`order_financials` 0件・`order_commissions` 0件・スタッフ3人・`is_employee` 0人。他社は見ていない。

## 2. 共用部品

部品＝1か所で作り、複数の場所から呼ぶ物。

- 粗利の部品 `load_order_sales`。呼ぶ側: `backend/app/routers/analytics.py:585`、`backend/app/routers/goals.py:382`、`backend/app/routers/order_financials.py:147`。ホームは `order_totals_query`（`backend/app/routers/dashboard.py:27`）。
- 既存顧客への切り替え `promote_lead_if_customer`（`backend/app/services/customer_conversion.py:75`）。
- 権限は `public.permissions` の行を足すと既存の全社のオーナーとシステム管理者に届く（`backend/app/auth/dependencies.py:541`、`backend/app/auth/system_roles.py:40`）。
- 画面の金型: `frontend/src/components/DataTable.tsx`・`Tabs`・`PageLayout`・`SectionCard`。

## 3. 非共用部品（共用にできるのに分かれている物）

- 粗利の式が2つある。`backend/app/services/order_sales.py:9`（請求−仕入れだけ）と、`backend/app/schemas/order_financial.py:72` の `compute_derived`（手入力の費用10種）。
- 決済手数料が2か所: `invoices.payment_fee`（`backend/app/services/tenant.py:913`）と `order_financials.paypal_fee`。
- 仕入れ送料が2か所: `order_purchase_details.purchase_shipping` と `order_financials.purchase_shipping`（`backend/app/schemas/order_financial.py:31`）。
- 報酬設定の画面は素の fieldset を使う（`frontend/src/pages/commission-settings/CommissionSettingsPage.tsx:161`）。黒い枠は金型ではなくブラウザ標準の枠。

## 4. ルールの所在

- 画面の文字は `t()`（ADR-027）、色と寸法（ADR-067）、金型（ADR-144）。
- 移行は構造だけ（ADR-155・ADR-1007、`scripts/check-migration-value-writes.py`）。在る物は触らない（ADR-1037）。
- 人の正本は `public.users.id`（ADR-1008）。顧客は3条件（ADR-1091）。
- 既存ADRの検索（語: 報酬・粗利・commission・還付）: ADR-021（注文と報酬）・ADR-104（売上管理。44-90行に粗利と還付の分類）・ADR-105（トラブルと返金）・ADR-1098（請求書と注文の割り当て）。

## 5. 維持の仕組み

- 粗利の式は `backend/tests/test_order_sales_pg.py` が守る。
- 権限の欠けは `backend/tests/test_permission_catalog.py:24` が0件で守る。
- 守り手が無い所: 「粗利の式が2つに増えていないか」を見る物が無い。空の費用を0円と数えるのを止める物が無い。

## 6. 設計図との対照

| 項目（正の文書） | 今 | 判定 | 扱い |
|---|---|---|---|
| 粗利は全費用を引く（PO 2027-01-01） | 仕入れ代金だけ（`backend/app/services/order_sales.py:9`） | 不足 | 足す |
| 還付は自動（`docs/adr/ADR-104-sa-payment-confirmation-status-pnl.md`） | 手入力（`backend/app/schemas/order_financial.py:41`） | 不足 | 自動にする |
| 報酬は発送した月（PO） | 再計算を押した時刻の月（`backend/app/routers/order_commissions.py:539`） | 不足 | 変える |
| 営業は2つ（PO） | 1つ（`backend/app/services/tenant.py:2132`） | 不足 | 足す |
| 支払い状況（PO） | 記録が無い | 不足 | 足す |
| 設定の履歴（PO） | 上書き（`backend/app/services/tenant.py:2356`） | 不足 | 足す |
| 費用は空なら進めない（PO） | `backend/app/services/order_flow.py` の入金・仕入れ確定・発送とも見ていない | 不足 | 足す |
| 再計算ボタン | ある | 余剰 | 除く |
| サイドメニューの報酬管理 | `frontend/src/components/DesktopShell.tsx:346` | 余剰 | 除く |
| 役員・社員の印で0円（`backend/app/services/commission_calculator.py:122`） | ある | 一致 | 残す |

## 7. ノイズと境界

- 見ない範囲: 時給・リードや商談の件数単価・人ごとの設定（後の作業）、返金と返送の入力画面（次回）。
- 請求書の無い古い注文は、手入力の売上情報だけで粗利を出している（`backend/app/routers/order_financials.py:139`）。報酬の対象にしない。
- 調べる中で見えた別の欠け: FedEx の金額が取れないと0・USD が入る（`backend/app/services/fedex_ship.py:203`）。PayPal 手数料は通貨を捨てている（`backend/app/services/paypal_payments.py:310`）。どちらも今回直す。

## 検算

表の行番号は、設計担当が同じ版で `grep -n` により引き直した。試験の実行と実画面の確認は、この時点では行っていない。
