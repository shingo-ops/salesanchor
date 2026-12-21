# recon — Discord メニューの3点の直し

> この文書は何か（専門用語なしの1行）:
> Discord の設定画面の名前・不要な案内ボタン・知らせの送り先の置き場所を直す前に、今の作りを確かめた記録。

- 基準: `origin/main` 207e640a6（2026-12-22 05:35 JST 合流の #5943 の後）
- 作業場所: `/Users/tanizawashingo/worktrees/salesanchor/release-discord-menu-cleanup`

## PO の依頼（原文の要点）

- 「まずDiscord連携設定の名称をDiscordに変更」
- 「Git Hubの開発リポジトリにリンクが繋がっていて、開発内容が流出する要因になるのでGit hubのリポジトリを添付することは禁止する」
  - 消す表示の確認に PO は「2」と答えた: 「手順を見る」のボタンだけを消し、「次に　Botの役職をPartner / Memberより上へ移動」の文は残す。
- 「ビジネス設定の通知設定メニューのDiscordのwebhookを登録するページをDiscord連携の自社用タブ内に移動させる、自社サーバー側に設定する項目のためＳＳＯＴさせる」

## 既存ADR・仕様の確認

`docs/adr/FEATURE-INDEX.md` を discord / 通知 で探した結果:

- `docs/adr/FEATURE-INDEX.md:77` ADR-009（Discord Gateway）と `docs/specs/discord-server-management/README.md`。自社用サーバーの登録の正本。知らせの webhook の置き場所の記述は無い。
- `docs/adr/ADR-091-discord-bot-scope-definition.md:36` 「知らせの部屋の webhook を作る｜設計済み（discord-server-management 第2段）」。Bot が webhook を作る将来の話で、今回の人が URL を登録する欄とは別。今回は触らない。
- ADR-027（画面の文字は t() 経由）・ADR-144（UI の部品は金型から）・ADR-067（色などはデザイントークン）を守る。
- 区分は ADR-1015。

## 1. 名前（Discord連携設定）

- `/Users/tanizawashingo/worktrees/salesanchor/release-discord-menu-cleanup/frontend/src/locales/ja.json:285` `"discordConfig": "Discord 連携設定"`（nav の下）
- `/Users/tanizawashingo/worktrees/salesanchor/release-discord-menu-cleanup/frontend/src/locales/en.json:285` `"discordConfig": "Discord Integration"`
- このキーを読む場所（値を変えれば全部そろう。名前の置き場所は1か所）:
  - `frontend/src/config/routeTitles.ts:49`
  - `frontend/src/constants/menuPermissions.ts:71`（ロール画面の表示名）
  - `frontend/src/pages/admin/AdminHubPage.tsx:36`
  - `frontend/src/pages/admin/DiscordConfigPage.tsx:324,333,342`（`PageLayout navKey="nav.discordConfig"`）
  - `frontend/src/pages/management-center/ManagementCenterPage.tsx:78`
- 試験: `frontend/src/pages/management-center/ManagementCenterPage.test.tsx:22` が `"discord-config": "Discord Integration"` を期待している。直す必要がある。

## 2. GitHub へのリンク

- 出荷するコードで github.com/shingo-ops を含むのは1ファイルだけ（`grep -rln "github\.com/shingo-ops" frontend/src backend/app lp` の結果）:
  - `/Users/tanizawashingo/worktrees/salesanchor/release-discord-menu-cleanup/backend/app/routers/discord_auto_setup.py:64-67` `_ROLE_ORDER_GUIDE_URL = ("https://github.com/shingo-ops/salesanchor/blob/main/docs/runbooks/discord-role-order-guide.md")`
  - 同 `:80` `role_order_guide_url: str = _ROLE_ORDER_GUIDE_URL`（自動セットアップの返事の欄）
  - 同 `:461` 返事を作るところ
- 画面: `/Users/tanizawashingo/worktrees/salesanchor/release-discord-menu-cleanup/frontend/src/pages/admin/DiscordConfigPage.tsx:302-310`
  - `.dc-next` の中に Badge「次に」、文「Botの役職を…」、`ButtonLink href={result.role_order_guide_url}`「手順を見る」。
  - `:61` に型の欄 `role_order_guide_url`。
- 欄を読む他の場所:
  - `backend/tests/test_discord_auto_setup.py:194` `assert "role_order_guide_url" in body`
  - `frontend/api-contract/openapi.json:1561`（API の約束書き。`.github/workflows/api-contract-check.yml:38` で `python -m tools.export_openapi` から作り直して差を見る）
  - `frontend/src/pages/admin/DiscordConfigPage.test.tsx:71,99`
- 文言: `discordAutoSetup.guideLink`（ja「手順を見る」・en「See how」）。使う場所は `DiscordConfigPage.tsx:307` だけ。
- 見張りの手本: `frontend/src/components/srOnlySsot.test.ts`（frontend/src を走査する vitest）、`backend/tests/test_channel_master_literals.py`（backend/app を走査する pytest）。
- 試験が流れる条件: `.github/workflows/frontend-check.yml:5-6` は frontend/** の変更で走る。`.github/workflows/test.yml:8-12` の pytest は backend の変更が無いと即時成功で終わる。

## 3. 知らせの送り先（Discord の webhook）の置き場所

- 今の画面: `/Users/tanizawashingo/worktrees/salesanchor/release-discord-menu-cleanup/frontend/src/pages/notifications/NotificationsPage.tsx`（234行）
  - `:42-103` 送り先の読み込み・追加・編集・削除（API `/notification-channels` と `/notification-event-types`）
  - `:112-116` 追加ボタン（`notifications.manage` のときだけ）
  - `:117-171` 追加と編集の Modal
  - `:173` `NoticeFallbackSection`「担当者がいないときに受け取る人」（Discord ではない。通知設定に残す）
  - `:174-231` 送り先の DataTable
  - `:108` 画面の説明 `settings.subtitle`（ja「Webhook通知チャネルを設定・管理します。」）。使う場所はここだけ。
- 道: `frontend/src/App.tsx:309`（`/settings`）と `frontend/src/App.tsx:450`（`/management-center/notifications`）。
- API の権限: `backend/app/routers/notifications.py:83-84` 読むのは `notifications.view`、`:92-93` 書くのは `notifications.manage`。
- メニュー: `frontend/src/pages/management-center/ManagementCenterPage.tsx:94` 通知設定、`frontend/src/constants/menuPermissions.ts:89` 表示条件 `notifications.manage`。
- 移す先: `frontend/src/pages/admin/DiscordConfigPage.tsx:357` で自社用タブは `<DiscordOwnServerPanel />` を描く。`frontend/src/pages/admin/DiscordOwnServerPanel.tsx`（407行）は `Card` 1枚で、権限は `tenant.profile.*`。
- この画面の部品を使う試験:
  - `frontend/src/components/FormActionButtonMigration.test.tsx:5,17`（追加の Modal の動き）
  - `frontend/src/lib/query/batch3dPages.test.tsx:17,86`（2回目は前の中身をすぐ出す。`.page-layout-title-row .sa-spinner` を見る）

## 未確認

- なし（本番の画面の文字は 2026-12-22 に Chrome で読んだ。自社用タブの中はコードで確かめた）。
