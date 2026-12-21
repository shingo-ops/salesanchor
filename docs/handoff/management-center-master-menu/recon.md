# recon — 管理センターのマスタ管理分離

> この文書は何か（専門用語なしの1行）:
> 管理センターのメニューを分けても、画面の行き先・権限・データが変わらないことを確認した記録。

- 親（あるべき姿＋KGI）: [管理センター](../../specs/management-center/README.md)
- 設計: [design.md](./design.md)
- 実測起点: `origin/main` `688151038`

## 既存ADR・仕様の確認

| 根拠 | 確認内容 |
|---|---|
| `docs/adr/ADR-027-ui-internationalization.md` | メニューを含むUI文言は日本語・英語の両方で管理する。 |
| `docs/adr/ADR-087-hub-shell-layout-standard.md` | 管理センターは左サブナビと右コンテンツのハブ構成を使う。 |
| `docs/adr/ADR-149-submenu-ssot-link-mode.md` | 管理センターの縦メニューは `SubMenu` に集約する。 |
| `docs/specs/management-center/ideal-state.md` | 管理センターは基盤データを管理するページである。PO原文のため変更しない。 |
| `docs/specs/management-center/kgi.md` | 承認済みKGIは3分類を記載している。今回の限定整理だけでは変更しない。 |

## 現在の配線

| 対象 | 実測した事実 |
|---|---|
| メニュー構成 | `frontend/src/pages/management-center/ManagementCenterPage.tsx` が既存 `SubMenu` にグループとリンクを渡す。 |
| 既存URL | `frontend/src/App.tsx:438-443` に `status-master`、`conditions`、`product-categories`、`units`、`note-master` の5子ルートがある。 |
| 権限SSOT | `frontend/src/constants/menuPermissions.ts:73-79` が5メニューの表示条件を定義する。 |
| データ・API | 今回の差分に `backend/`、`migrations/`、API契約、DBスキーマは含まれない。 |
| 文言キーの共用（2026-12-22 Opus 追記） | `nav.statusMaster` などの5キーは、メニュー（`frontend/src/pages/management-center/ManagementCenterPage.tsx:61-65`）のほか、5画面の見出し（`navKey`）、`frontend/src/config/routeTitles.ts:51-52`、`frontend/src/constants/menuPermissions.ts:74-78` 経由の役割設定画面（`frontend/src/pages/roles/RolesPage.tsx:224`）でも使われる。詳しくは design.md「同じ名前を使う場所」。 |
| UI部品 | `ManagementCenterPage` は既存 `PageLayout` と `SubMenu` を使用する。新規CSS・色・寸法・UI部品は不要。 |

## 未確認の解消

| 確認項目 | 解消方法 |
|---|---|
| メニューのグループとURL | Playwright E2Eで5リンクの表示位置とhrefを確認する。 |
| 権限が無い場合の表示 | Playwright E2Eで5項目の表示権限を外し、マスタ管理グループが消えることを確認する。 |
| 文言の対 | `frontend/src/locales/ja.json` と `frontend/src/locales/en.json` の同じキーを更新し、単体テストで英語表示を確認する。 |
