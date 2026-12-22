# recon — Discord「知らせの送り先」の表が右で切れる件

作成: 2026-12-22 22:14 JST・Claude Opus（設計担当）
基準: origin/main 97453a9eb（`git fetch` 後）

## 1. PO の報告と依頼

- 2026-12-22 22:10 の画面写しで、自社用タブ「知らせの送り先」の表が右で切れていた。見えていたのは「チャンネル名」と「Webhook URL」の列だけ。
- 鉛筆の印（編集）と「削除」は表の横の帯を右へずらさないと見えない。
- PO の答えは「1,3のハイブリッド」。つまり、表をページに収めつつ（案1）、Discord のページの幅も広げる（案3）。

## 2. 既存 ADR とルール（着手前の検索）

- `git grep -il "discord" docs/adr/` では、表の幅を決める ADR は見つからなかった。
- ADR-067（デザイントークン強制）: 幅は tokens.css の変数で指定し、数値をじかに書かない。
- ADR-144（UI ガバナンス）: 既存の部品（DataTable）の機能を使い、自作しない。
- ADR-027（i18n）: 今回は文言を足さない。

## 3. 観測した事実（file:line）

- 本番ページ（get_page_text・22:2x JST）: 表には5列（チャンネル名 / Webhook URL / 通知の種類 / ステータス / 操作）と4行がある。URL は約120字。通知の種類はどれも1つで、一番長いのは「部屋の外の書き込み（Discord）」。
- `frontend/src/pages/admin/DiscordWebhookChannelsSection.tsx:193`
  `<span className="mono" style={{ maxWidth: 'var(--col-width-url)', overflow: 'hidden', textOverflow: 'ellipsis' }}>`
  - span は inline 要素なので、max-width と overflow が効かない。そのため URL が全部出て、表が横に伸びる。これが切れる原因。
  - 色やサイズではなく、配置の値を `style=` に直書きしている。
- `frontend/src/components/DataTable.tsx:49-51`: 列には `width` と `ellipsis` の指定がある。`ellipsis: true` にすると1行に収め、はみ出しは「…」になる。width があれば、その値が max-width になる。
- `frontend/src/components/DataTable.tsx:444-452`: ellipsis の列は `div.comp-table__cell-ellipsis` で包まれ、`style={{ maxWidth: col.width }}` が付く。title が付くのは、中身が文字列のときだけ。
- `frontend/src/components/DataTable.css:66-75`: `.comp-table__cell-ellipsis { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; max-width: var(--comp-table-ellipsis-max-w) }`
- `frontend/src/components/DataTable.css:12-14`: 表の外枠は `overflow-x: auto` で、これが横の帯を出している。
- `frontend/src/components/DataTable.css:28-31`: 表の幅は 100% で、`min-width: var(--comp-table-min-width)`（480px）。
- `frontend/src/tokens.css:484`: `--col-width-url: 300px; /* URL表示カラム */`
- `frontend/src/tokens.css:527`: `--comp-card-padding: var(--space-6)`（24px）
- `frontend/src/pages/admin/discord-config.css:6-11`: `.dc-page { max-width: calc(var(--space-12) * 14); /* 672px */ }`
- `frontend/src/pages/admin/DiscordConfigPage.tsx:331,340`: `.dc-page` を使うのは Discord ページ（顧客用と自社用の両方のタブ、および読み込み失敗時）だけ。`git grep dc-page` の結果は、この2か所と css の1か所。
- `.dc-page` が 672px のとき、表に使える幅は 672 − 24×2 = 624px。今は URL 列だけで約1000px を超えて伸びている。

## 4. 未確認

- 直したあとの実際の列の幅。直した版を本番に出して、画面写しで確かめる（design.md の K1〜K3）。
