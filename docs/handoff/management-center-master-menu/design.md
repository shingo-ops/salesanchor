# design — 管理センターのマスタ管理分離

> この文書は何か（専門用語なしの1行）:
> 大きすぎる管理センターのメニューを、データと設定値に分けて探しやすくするための変更手順。

- 親（あるべき姿＋KGI）: [管理センター](../../specs/management-center/README.md)
- 現状確認: [recon.md](./recon.md)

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

1. `ManagementCenterPage.tsx` の既存 `SubMenu` グループ定義だけを変更する。
2. `ja.json` と `en.json` に同じ `managementCenter.sectionMasters` キーを追加し、既存5ラベルを短縮する。
3. 単体テストで英語のグループ分離と短縮後ラベルを確認する。
4. Playwright E2Eで日本語のグループ、5リンク、href、権限なし時の非表示を確認する。

## 受入条件と検証

| 受入条件 | 検証 |
|---|---|
| 5項目がデータ管理に表示されない | `ManagementCenterPage.test.tsx` とPlaywright E2E。 |
| 5項目がマスタ管理に各1件表示される | `ManagementCenterPage.test.tsx` とPlaywright E2E。 |
| 各リンクのURLと権限が変わらない | E2Eのhref確認と `menuPermissions.ts` の差分なし確認。 |
| 日本語・英語の表示が揃う | locale JSONのキー一致検査、単体テスト。 |
| DB・API・デザイン部品を変えない | `git diff --name-only` とUIガバナンス検査。 |

## 外部・過去事例の参照と我々への応用

該当なし。既存の `SubMenu` と承認済みADRに沿う限定的な並べ替えであり、新しいUIパターンや外部サービスを導入しない。

## トレードオフ

- 利点: 値の設定画面を「データそのもの」と分け、目的の項目を探しやすくする。
- 影響: 既存の理想設計図は3分類のままである。PO原文と承認済みKGIを今回の限定変更で書き換えないため、この差分は本書で明示する。

## 維持の仕組み

- 守り手: `frontend/src/pages/management-center/ManagementCenterPage.test.tsx`、`frontend/tests-e2e/management-center-menu.spec.ts`
- 対象: 5つの設定値メニューがデータ管理へ戻ること、表示名に「マスタ」が戻ること、URL・権限が変わること。
- 関所: `frontend/AGENTS.md` のi18n・E2E更新規則、およびCIのfrontend test・E2E・UIガバナンス検査。
