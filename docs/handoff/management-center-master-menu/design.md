# design — 管理センターのマスタ管理分離

> この文書は何か（専門用語なしの1行）:
> 大きすぎる管理センターのメニューを、データと設定値に分けて探しやすくするための変更手順。

- 親（あるべき姿＋KGI）: [管理センター](../../specs/management-center/README.md)
- 現状確認: [recon.md](./recon.md)（`docs/handoff/management-center-master-menu/recon.md`）
- 対象ADR: ADR-027, ADR-087, ADR-149, ADR-1015（前の3件の根拠は recon.md「既存ADR・仕様の確認」。ADR-1015 は区分）

## 目的と範囲

管理センターの「データ管理」から、ステータス・状態・カテゴリ・単位・備考を「マスタ管理」へ移す。各リンクの表示名から「マスタ」を取り除く。

変更するのはメニューのグループとラベルだけである。既存URL、権限、画面の内容、API、DB、migration、RLS、CSV画面は変更しない。

## 最終形

| グループ | 日本語 | 英語 | URL | 表示条件 |
|---|---|---|---|---|
| データ管理 | 仕入先 | Suppliers | `/management-center/suppliers` | `suppliers.view` |
| データ管理 | データ管理 | Data Management | `/management-center/data` | `erp.view` |
| マスタ管理 | ステータス | Status | `/management-center/status-master` | `suppliers.view` |
| マスタ管理 | 状態 | Condition | `/management-center/conditions` | `conditions.view` |
| マスタ管理 | カテゴリ | Category | `/management-center/product-categories` | `product_categories.view` |
| マスタ管理 | 単位 | Unit | `/management-center/units` | `suppliers.view` |
| マスタ管理 | 備考 | Note | `/management-center/note-master` | `suppliers.view` |

## 実装

1. `frontend/src/pages/management-center/ManagementCenterPage.tsx` の既存 `SubMenu` グループ定義だけを変更する。
2. `frontend/src/locales/ja.json` と `frontend/src/locales/en.json` に同じ `managementCenter.sectionMasters` キーを追加し、既存5ラベルを短縮する。
3. 単体テストで英語のグループ分離と短縮後ラベルを確認する。
4. Playwright E2Eで日本語のグループ、5リンク、href、権限なし時の非表示を確認する。

## 受入条件と検証

| 基準 | 検証方法 |
|---|---|
| 5項目がデータ管理に表示されない | `frontend/src/pages/management-center/ManagementCenterPage.test.tsx` とPlaywright E2E。 |
| 5項目がマスタ管理に各1件表示される | `frontend/src/pages/management-center/ManagementCenterPage.test.tsx` とPlaywright E2E。 |
| 各リンクのURLと権限が変わらない | E2Eのhref確認と `frontend/src/constants/menuPermissions.ts` の差分なし確認。 |
| 日本語・英語の表示が揃う | locale JSONのキー一致検査、単体テスト。 |
| DB・API・デザイン部品を変えない | `git diff --name-only` とUIガバナンス検査。 |
| 5画面の見出しと役割設定画面の名前からも「マスタ」が消える | 本番で管理センターの5画面と役割設定画面を開いて目視（Chrome）。 |

## 同じ名前を使う場所（2026-12-22 Opus 追記）

5つの名前の文言キーは、メニューのほかに次の場所でも使われている。キーを共通のまま短くするので、ここも同じ名前に変わる。

| 場所 | 根拠 | 変更前 → 変更後（日本語） |
|---|---|---|
| 5画面の見出し | `frontend/src/pages/status-master/StatusMasterPage.tsx:311`、`frontend/src/pages/conditions/ConditionsPage.tsx:366`、`frontend/src/pages/product-categories/ProductCategoriesPage.tsx:235`、`frontend/src/pages/units/UnitsPage.tsx:200`、`frontend/src/pages/note-master/NoteMasterPage.tsx:355`（`navKey`） | ステータスマスタ→ステータス、状態マスタ→状態、商品カテゴリ→カテゴリ、単位マスタ→単位、備考マスタ→備考 |
| ブラウザのタブ名 | `frontend/src/config/routeTitles.ts:51-52` | 状態マスタ→状態、商品カテゴリ→カテゴリ |
| 役割（権限）設定画面の行の名前 | `frontend/src/constants/menuPermissions.ts:74-78`（labelKey）→ `frontend/src/constants/menuPermissions.ts:113-114`（rowMenuLabelKey）→ `frontend/src/pages/roles/RolesPage.tsx:224` | 仕入先・ステータスマスタ・単位マスタ・備考マスタ → 仕入先・ステータス・単位・備考 など |

選んだ形: キーは共通のまま、全部の場所で「マスタ」を外す。同じ項目の名前を1か所（`frontend/src/locales/ja.json`／`frontend/src/locales/en.json` の `nav.*`）で持ち、名前の置き場所を増やさないためである。メニュー用に別のキーを足す案は、同じ項目に名前が2つでき、置き場所も増えるので採らない。

役割設定画面の区分（データ管理）は `frontend/src/constants/menuPermissions.ts` の `section: "data"` のままで、本便では変えない（権限の配線を変えない範囲のため）。

DB の区分名「状態マスタ」（`frontend/src/pages/roles/rolePermissionRows.test.ts:39-42`）は DB の値の写しで、画面の文言キーとは別物である。本便では変わらない。

## 区分と PO 承認（ADR-1015 A）

区分: A。新しい機能（メニューに新しいグループを足す）に当たるため（`docs/adr/ADR-1015-autonomy-b-class-no-po-approval.md:21`）。

- 日時: 2026-12-22 00:25 JST ごろ（チャット）
- 問い: 振込先フォームの修正 PR と管理センターのメニュー PR を承認するか、メニューの名前をどこまで短くするか
- PO の返答（原文）: 「1. 両方を承認し、メニューの名前は全部の場所で「マスタ」を外す【おすすめ】：同じ項目の名前がどこでも同じになります。名前の置き場所も1か所のままです。承認後、私が 修正 PR のマージ、本番反映、メニュー PR の作成、本番の画面確認まで進めます。」
- 意味: 本書の受入条件と設計、および上の「同じ名前を使う場所」の変更を PO が承認した。GO は ADR-1003 の委任により Claude Opus が出す。

## 外部・過去事例の参照と我々への応用

該当なし。既存の `SubMenu` と承認済みADRに沿う限定的な並べ替えであり、新しいUIパターンや外部サービスを導入しない。

## トレードオフ

- 利点: 値の設定画面を「データそのもの」と分け、目的の項目を探しやすくする。
- 影響: 既存の理想設計図は3分類のままである。PO原文と承認済みKGIを今回の限定変更で書き換えないため、この差分は本書で明示する。

## 維持の仕組み

- 守り手: `frontend/src/pages/management-center/ManagementCenterPage.test.tsx`（CI で毎回動く）。`frontend/tests-e2e/management-center-menu.spec.ts` は書いてあるが、いまは CI で動かない（下の注記）。
- 対象: 5つの設定値メニューがデータ管理へ戻ること、表示名に「マスタ」が戻ること、URL・権限が変わること。
- 関所: `frontend/AGENTS.md` のi18n・E2E更新規則、およびCIのfrontend test・UIガバナンス検査。
- 注記（2026-12-22 Opus 追記、PO「1」）: 全部の Playwright E2E を流す仕事は `.github/workflows/e2e.yml:294` の `if: false # 一時停止 2026-06-01` で止めてあり、上の E2E は CI で動かない（PR #5942 の `gh pr checks` で skipping）。E2E を検証方法に挙げた受入表の行は、いまは単体テストと、本番の管理センター・5画面・役割設定画面を Chrome で開く目視で確かめる。2026-12-22 02:10 JST の本番反映のあとに目視で合格を確かめた。E2E の仕事を動かし直したときは、この注記を外す。
