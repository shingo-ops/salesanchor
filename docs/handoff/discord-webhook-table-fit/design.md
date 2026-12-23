# 設計 — Discord「知らせの送り先」の表をページに収める

版: 第1版 2026-12-22 22:14 JST・Claude Opus（設計担当）
根拠: docs/handoff/discord-webhook-table-fit/recon.md
PO の決定: 2026-12-22「1,3のハイブリッド」。表をページに収め（案1）、Discord のページも広げる（案3）。
前の作業: docs/handoff/discord-menu-cleanup/design.md（#5944）。この作業で表を通知設定から自社用タブへ移したが、ページが狭くなったことを確かめていなかった。今回はその直し。

## 1. 目的

自社用タブで、送り先ごとの鉛筆の印（編集）と「削除」を、表の帯をずらさずに見て押せるようにする。

## 2. 対象と対象外

- 対象
  - `frontend/src/pages/admin/DiscordWebhookChannelsSection.tsx` の URL 列の書き方
  - `frontend/src/pages/admin/discord-config.css` の `.dc-page` の最大幅
- 対象外
  - DataTable の部品そのもの
  - tokens.css
  - 文言（ja.json / en.json）
  - サーバー側
  - 送り先の追加・編集・削除の動き
  - 権限
  - スマホ幅の表示（DataTable の既存の動きのまま）

## 3. 変更前と変更後

### 3-1. URL 列（DiscordWebhookChannelsSection.tsx 190-194 行目付近）

変更前:
```tsx
{
  key: "webhook_url",
  header: t("notifications.webhookUrlLabel"),
  renderCell: (ch) => (
    <span className="mono" style={{ maxWidth: 'var(--col-width-url)', overflow: 'hidden', textOverflow: 'ellipsis' }}>{ch.webhook_url}</span>
  ),
},
```
変更後:
```tsx
{
  key: "webhook_url",
  header: t("notifications.webhookUrlLabel"),
  width: "var(--col-width-url)",
  ellipsis: true,
  renderCell: (ch) => (
    <span className="mono" title={ch.webhook_url}>{ch.webhook_url}</span>
  ),
},
```
- 1行に収め、はみ出しは「…」にする。この仕組みは DataTable の既存の `ellipsis` 機能（`frontend/src/components/DataTable.tsx:444-452`）にまかせる。幅の上限は既存の変数 `--col-width-url`（300px）を使う。
- 中身が文字列でないため、DataTable は title を自動で付けない（`frontend/src/components/DataTable.tsx:452`）。そこで span に title を付ける。指を乗せると全文が出る。
- `style=` の直書きはなくす。

### 3-2. ページの最大幅（discord-config.css 6-11 行目）

変更前: `max-width: calc(var(--space-12) * 14); /* 672px: 読みやすい行長 */`
変更後: `max-width: calc(var(--space-12) * 18); /* 864px: 知らせの送り先の表（5列）が横の帯なしで収まる幅 */`

- 既存の書き方（間隔の変数の倍数）を変えない。新しい生の数値は入れない。
- 顧客用タブも同じ幅になる。PO は案3で「文が横に長くなる」ことを承知のうえで選んでいる。

## 4. 影響の範囲

- `.dc-page` を使うのは `DiscordConfigPage.tsx:331,340` だけ（recon §3）。ほかの画面は変わらない。
- 列の定義は、この部品の中だけで使っている。

## 5. 代替案

- 案1だけ（672px のまま URL を「…」にする）: 表に使える幅は 624px。URL 332 と操作約124、状態約92を足すと 548px で、残りは 76px。名前と種類の列がひどく細くなるので採らない。
- 案3だけ（幅だけ広げる）: URL が全部出たままなので、どれだけ広げても切れる。採らない。
- DataTable の min-width や部品を変える: ほかの全部の表に効くので採らない。

## 6. リスクと対処

- リスク: 864px でも、名前と種類が長いと横の帯が出る。
  - 対処: 名前と種類の列は折り返す。おおよその計算では、864 − 48 = 816px のうち URL 332、状態約92、操作約124 で、残りは約268px。本番の画面写しで K1 を確かめる。足りなければ止めて PO に聞く。
- リスク: 「…」で URL の最後が見えなくなる。
  - 対処: 指を乗せると全文が出る（title）。編集の窓では全文が見える。

## 7. 受け入れの条件

| 基準 | 検証方法 |
|---|---|
| K1: PC 幅（画面の横1280以上）の本番の自社用タブで、表の5列の見出し（チャンネル名・Webhook URL・通知の種類・ステータス・操作）と、各行の鉛筆の印と「削除」が、帯をずらさずに見える | 本番反映後に Chrome で画面写しを撮る |
| K2: URL は1行で、途中から「…」になっている | K1 の画面写しを拡大して見る |
| K3: 顧客用タブが崩れずに出る | 本番の顧客用タブの画面写し |
| K4: URL 列に `style=` の直書きがない | `grep -n "style=" frontend/src/pages/admin/DiscordWebhookChannelsSection.tsx` で URL 列の行に出ないこと |
| K5: 型・試験・lint が通る | CI の全部の確かめが pass（fail が0） |

## 8. 外部・過去事例

- 過去事例: 社内の DataTable は、ellipsis 列で在庫表の商品名などをすでに「…」にしている（`frontend/src/tokens.css:493` `--comp-inventory-title-max-w`）。同じ機能を使う。
- 外部事例: 不要。既存の部品の既存の機能を使うだけで、新しい方式を入れないため。

## 9. 維持の仕組み

- 列の幅は tokens.css の `--col-width-url` が正本。
- 「…」にする仕組みは DataTable の `ellipsis` が正本。この画面の中に独自の省略の書き方を残さない。
- ページの幅は `frontend/src/pages/admin/discord-config.css` の `.dc-page` 1か所だけ。
- 守り手: .github/workflows/design-token-guard.yml（CI の ADR-067 チェック。色・寸法の直書きを止める）と、この画面を直すときの設計担当（Claude Opus）。

## 10. 設計審査（Architect・同じ AI の自己審査）

- 判定: APPROVE（2026-12-22 22:2x JST・Claude Opus）
- 根拠:
  - 変更は2ファイルで、どちらの行も recon の file:line で確かめた。
  - 既存の部品の機能と変数だけを使い、新しい生の数値を入れない（ADR-067・ADR-144）。
  - 受け入れの条件は、画面写しと grep と CI で○×が決まる。
- 未解決: 864px で収まるかは、計算による見込み。K1 の本番の画面写しで確かめ、×なら止めて PO に聞く。
