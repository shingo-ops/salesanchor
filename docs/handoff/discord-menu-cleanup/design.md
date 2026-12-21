# design — Discord メニューの3点の直し

> この文書は何か（専門用語なしの1行）:
> Discord の設定画面の名前を短くし、開発用の場所へ飛ぶボタンを消し、知らせの送り先を Discord の自社用タブ1か所にまとめる手順。

- 親（あるべき姿）: [discord-server-management](../../specs/discord-server-management/README.md)
- 現状確認: [recon.md](./recon.md)（`docs/handoff/discord-menu-cleanup/recon.md`）
- 対象ADR: ADR-027, ADR-067, ADR-144, ADR-1015（根拠は recon.md「既存ADR・仕様の確認」）
- 区分（ADR-1015）: B（画面と API の返事の欄1つ。DB・migration・本番の scripts・deploy.yml に触れない）
- PO 承認: 2026-12-22 の依頼文（recon.md「PO の依頼」）と、消す表示の問いへの答え「2」（「手順を見る」だけ消す）

## 目的（PO の言葉）

1. 「Discord連携設定の名称をDiscordに変更」
2. 「Git hubのリポジトリを添付することは禁止する」。開発の中身が外へ漏れる元を無くす。
3. 「Discordのwebhookを登録するページをDiscord連携の自社用タブ内に移動させる…ＳＳＯＴさせる」。送り先を登録する場所を1か所にする。

## 対象と対象外

- 対象: 画面の文言、Discord の設定画面、通知設定の画面、自動セットアップの返事の欄 `role_order_guide_url`、試験、API の約束書き `frontend/api-contract/openapi.json`。
- 対象外: DB・migration・RLS・権限の名前と配り方、`/notification-channels` の API、道（URL）、`NoticeFallbackSection`、`docs/runbooks/discord-role-order-guide.md`（文書は残す。画面から飛ばないだけ）、Bot が webhook を作る将来の話（ADR-091 の 9 番）。

## 変更の前と後

| 場所 | 前 | 後 |
|---|---|---|
| メニュー・見出し・ロール画面の名前 | Discord 連携設定 / Discord Integration | Discord / Discord |
| 自動セットアップの結果の行 | 「次に」＋文＋「手順を見る」ボタン（GitHub へ飛ぶ） | 「次に」＋文だけ |
| 自動セットアップの返事 | `role_order_guide_url`（GitHub の URL） | 欄ごと無い |
| 知らせの送り先（Discord webhook）の一覧・追加・編集・削除 | 管理センター ＞ 通知設定 | Discord ＞ 自社用タブ（サーバー登録の下） |
| 通知設定の画面 | 送り先＋「担当者がいないときに受け取る人」 | 「担当者がいないときに受け取る人」だけ |

## 実装

### 1. 名前

- `frontend/src/locales/ja.json` の `nav.discordConfig` を `"Discord"` にする。`frontend/src/locales/en.json` の同じキーも `"Discord"` にする。キーは増やさない（読む場所5つは同じキーなので全部そろう）。
- `frontend/src/pages/management-center/ManagementCenterPage.test.tsx:22` の期待を `"discord-config": "Discord"` にする。

### 2. GitHub のリンクを消す

- `frontend/src/pages/admin/DiscordConfigPage.tsx`
  - `:61` の型の欄 `role_order_guide_url` を消す。
  - `:306-308` の `ButtonLink`（「手順を見る」）を消す。`.dc-next` の Badge と文は残す。
  - `ButtonLink` の import は他（`:373`・`:383`）で使うので残す。
- `frontend/src/locales/ja.json`・`en.json` から `discordAutoSetup.guideLink` を両方消す（使う場所が無くなる）。
- `backend/app/routers/discord_auto_setup.py`
  - `:64-67` の定数 `_ROLE_ORDER_GUIDE_URL` とその上のコメントを消す。
  - `:80` の返事の欄 `role_order_guide_url` を消す。
  - `:461` の `role_order_guide_url=_ROLE_ORDER_GUIDE_URL,` を消す。
- `backend/tests/test_discord_auto_setup.py:194` を `assert "role_order_guide_url" not in body` にする。
- `frontend/src/pages/admin/DiscordConfigPage.test.tsx:71,99` の `role_order_guide_url` を消す。
  - 「手順を見る」のリンクが出ないことの確かめを1つ足す（`queryByRole("link", { name: "See how" })` が null）。
- API の約束書きを作り直す: `cd backend && python -m tools.export_openapi ../frontend/api-contract/openapi.json`、続けて `cd frontend && npm run generate:api-types`（`.github/workflows/api-contract-check.yml:38,51` と同じ手順）。

### 3. 二度と入らないための見張り（no_repeat_mistake_rule）

- 新しい試験 `frontend/src/noRepoLinks.test.ts`:
  - `frontend/src` の .ts .tsx .js .jsx .json .css .html を全部読む。`github.com/shingo-ops` を含むファイルが0件であることを確かめる。
  - 書き方は `frontend/src/components/srOnlySsot.test.ts` と同じ（`readdirSync` で歩く）。
  - 試験ファイル自身が引っかからないよう、探す文字は `["github.com", "shingo-ops"].join("/")` のように組み立てる。
- 新しい試験 `backend/tests/test_no_repo_links.py`:
  - `backend/app` の全 .py（と .html .txt .json）を読む。同じ文字が0件であることを確かめる。
  - 書き方は `backend/tests/test_channel_master_literals.py` と同じ。探す文字は同じく組み立てる。
- 2本の試験の先頭のコメントに「出荷するコードに開発リポジトリへのリンクを書かない（PO 2026-12-22）」と書く。

### 4. 送り先を自社用タブへ移す

- 新しい部品 `frontend/src/pages/admin/DiscordWebhookChannelsSection.tsx` を作る。
  - 中身は `frontend/src/pages/notifications/NotificationsPage.tsx` の `:20-103`（型・関数・状態・読み込み・追加・編集・削除）、`:111-171`（失敗の文・追加ボタン・2つの Modal）、`:174-231`（DataTable）を移す。書き直さない。同じ部品・同じキー・同じ API を使う。
  - 外側は `Card`（`frontend/src/components/Card`）1枚にする。見出しは `discord-config.css` の `.dc-card-head` と `.dc-card-title` を使う。見出しの文は新しいキー `discordOwnServer.webhookTitle`（ja「知らせの送り先」・en「Notification destinations」）。
  - 見出しの右に、読み直し中だけ `<Spinner size="sm" />`（前は画面の見出しにあった）。
  - 追加ボタンは `ContentToolbar` を使わず、見出しの中に置く（`notifications.manage` のときだけ）。
  - 権限: 部品の中で `hasPermission("notifications.view")` が偽なら何も描かない（`null`）。読む API が `notifications.view` を求めるため（recon §3）。編集・削除・追加は前と同じく `notifications.manage`。
  - 先頭のコメントに権限の対応を書く（`DiscordOwnServerPanel.tsx:1-14` と同じ形）。
- `frontend/src/pages/admin/DiscordConfigPage.tsx:357` の自社用タブを `<DiscordOwnServerPanel />` と `<DiscordWebhookChannelsSection />` の2つにする（`<>…</>` で包む）。間は `dc-page` の既存の並びに任せる。足りなければ `discord-config.css` に `var(--space-*)` だけで間を足す。
- `frontend/src/pages/notifications/NotificationsPage.tsx` は移した分を消す。
  - 残すのは `PageLayout` と `NoticeFallbackSection`（`notifications.manage` のとき）。
  - 画面の説明を新しいキー `notifications.pageSubtitle`（ja「担当者がいないときに知らせを受け取る人を決めます。Discord への知らせの送り先は「Discord」の自社用タブで設定します。」・en「Choose who receives notices when no one is in charge. Set Discord notification destinations in the Own server tab of Discord.」）にする。
  - 使わなくなった `settings.subtitle` は ja・en の両方から消す。
- 試験:
  - `frontend/src/components/FormActionButtonMigration.test.tsx:5,17` の notifications の行を、新しい部品 `DiscordWebhookChannelsSection` を描く形にする。権限の偽物は `notifications.view` と `notifications.manage` の両方を真にする。
  - `frontend/src/lib/query/batch3dPages.test.tsx:17,86` の notifications の行を、新しい部品に替える（`route`・`at` は `/management-center/discord-config`、`spinner: false`）。見出しの回る印は別の試験で確かめる。
  - 新しい試験 `frontend/src/pages/admin/DiscordWebhookChannelsSection.test.tsx`:
    - (a) `notifications.view` が無いと何も出ない。
    - (b) `notifications.view` だけだと一覧は出るが追加ボタンは出ない。
    - (c) 両方あると追加ボタンが出る。
  - `NotificationsPage` を描くと `/notification-channels` を読まない、という試験を1つ足す。

## 守ること

- 画面の文字は全部 `t()`。ja と en は同じキー。
- 色・間・大きさは既存のクラスか `var(--*)` だけ。直の値は書かない。生の button・select・input は使わない（ADR-144・ADR-067）。
- 権限の名前と配り方、API、DB は変えない。

## 代わりの案と選んだ理由

- 案A（選択）: 部品を Discord の自社用タブへ移し、通知設定からは消す。登録の場所が1か所になる（PO の「ＳＳＯＴさせる」）。
- 案B: 両方の画面に同じ部品を出す。場所が2つになり、PO の依頼に合わない。
- 案C: 通知設定の画面ごと消す。「担当者がいないときに受け取る人」は Discord ではないので、置き場所が無くなる。

## 危ないところと対処

| 危ないところ | 対処 |
|---|---|
| Discord 画面は見えるが `notifications.view` が無い人に、読めない一覧が出て失敗の文が出る | 部品は `notifications.view` が無ければ描かない。試験 (a) |
| 返事の欄を消したことで古い画面が壊れる | 画面はその欄を読まなくなる。配備は画面と API が同時に替わる。古い画面が欄が無い返事を受けても、リンクを描かないだけで壊れない |
| 約束書きの作り直しで関係ない差が出る | 差は `role_order_guide_url` の消えた分だけであることを PR で確かめる |

## 受入条件と検証

| 基準 | 検証方法 |
|---|---|
| K1 メニューと見出しの名前が「Discord」 | `ManagementCenterPage.test.tsx`（en「Discord」）。本番で管理センターのメニューと画面の見出しを目で見る |
| K2 自動セットアップの結果に「手順を見る」が無く、「次に」の文は残る | `DiscordConfigPage.test.tsx`。本番の画面のコード（配った js）に `discord-role-order-guide` が0件 |
| K3 出荷するコードに `github.com/shingo-ops` が0件 | `noRepoLinks.test.ts` と `test_no_repo_links.py` が緑。`grep -rn "github.com/shingo-ops" frontend/src backend/app` が0件 |
| K4 自社用タブに送り先の一覧・追加・編集・削除がある | `DiscordWebhookChannelsSection.test.tsx`・`FormActionButtonMigration.test.tsx`。本番で自社用タブを開き、送り先の見出しと一覧が出ることを目で見る |
| K5 通知設定に送り先が無く、「担当者がいないときに受け取る人」は残る | 新しい `NotificationsPage` の試験。本番で通知設定を開いて目で見る |
| K6 API・DB・権限は変わらない | PR の差分に migrations・`backend/app/routers/notifications.py`・`menuPermissions.ts` が無い |
| K7 CI 全部緑 | `gh pr checks` |

## 外部事例

該当なし。社内の画面の置き場所と文言の直しで、外の事例が判断を変えないため。

## 維持の仕組み

- 守り手: `noRepoLinks.test.ts`（frontend の変更で走る）と `test_no_repo_links.py`（backend の変更で走る）。開発リポジトリへのリンクが戻ると CI が赤になる。
- 名前の置き場所は `nav.discordConfig` の1キーのまま。

## 戻し方

PR を revert する（DB の変更が無いので revert だけで戻る）。
