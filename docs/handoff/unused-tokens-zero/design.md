# design: 未使用デザイントークン 40件 → 0件（見た目を変えずに）

- 現在地: [docs/handoff/unused-tokens-zero/recon.md](recon.md)（基準 origin/main 31942f198）
- 関連 ADR: ADR-073（rubric #4「audit:unused-tokens が 0件」）・ADR-067（トークン強制・部品トークン表）・ADR-125（FedEx 色の出どころ）
- PO 決定: 2026-12-03「1」（古い書類にだけ名前が残る 14 件を消し、ADR と書類の一覧からも外す。予定の色の仕様は「対象が消えたため終了」とする。監査の数え方も直す。どこからも参照の無い 6 件も消す）
- 状態: 設計案作成済み・設計審査（自己審査）済み・PO 実装承認済み（2026-12-03）・実装済み（71fb4e11c）・合流前審査 APPROVE

## 1. 目的（KGI）

週次のデザイン監査が「未使用トークン 0 件」を報告し、どの画面の見た目も変わらない。

| # | 基準 | 検証方法 |
|---|---|---|
| K1 | 監査の出力が「✅ 未使用トークンはありません」 | 作業枝で `npm run audit:unused-tokens`（frontend/）の生出力 |
| K2 | 消した 21 件の名前が、本番に配る CSS に 0 回 | 作業枝の `npm run build` 後、dist/assets/*.css を 21 件の名前で数える（0）。合流後は本番の CSS を同じく数える |
| K3 | 残る CSS の値は変わらない（見た目が変わらない） | origin/main と作業枝の build CSS を比べ、差分が「消した 21 件の定義行と空になった @media ブロック」だけ（AY-2v と同じやり方） |
| K4 | 既存の見張りが緑 | 作業枝で check-color-token-sync.js・lint・build と、tokens.css の差分に `--event-color-` の行が 0。backend/tests/test_event_colors_tokens.py は PR の CI の必須チェック pytest で確かめる（クラウドに pytest が無いため・2026-12-03 改訂）。PR の CI 全部緑 |
| K5 | 監査の数え違いが直る | 直した監査を origin/main の写しに流すと 20 件（消す 21 件のうち、見本の説明文に名前が書かれた --inbox-panel-group-heading-size を除く 20 件）。直す前は 40 件 |
| K6 | 合流後の週次の回で 0 件 | 合流後の最初の定時の回（毎週月曜）の design-token-audit の実行記録で 0 件 |

## 2. 変更前後

### 2-1 監査の直し（frontend/scripts/check-unused-tokens.js）

変更前: `var(--x` の文字があれば、試験・見本・コメントの中でも「使用」と数える。名前を組み立てる使い方（`var(--event-color-${key})`）と見本ページの一覧（`name: "--bg-disabled"`）は「未使用」と数える。

変更後（4 点）:
1. 試験ファイル（名前が .test.ts / .test.tsx で終わるファイル）は数えない。見本（stories）は数え続ける。
2. コメント（`/* */`、行頭か空白の後の `//`）を除いてから数える。
3. `var(--頭-${` の形があれば、その頭で始まるトークンを全部「使用」とする。
4. 見本ページ（pages/design-system/DesignSystemPage.tsx）の `name: "--x"` は「使用」とする（同ページ :72 ほかで `var(${t.name})` として描くため）。

設計担当の写しで実測済み: 直す前 40 件 → 直した監査で 20 件（origin/main）→ 21 件を消し文を直した写しで「未使用トークンはありません」。

### 2-2 トークン 21 件を消す

recon.md「B 削除する 21 件」の定義行をすべて消す。`--schedule-allday-row-h` のタブレット上書き（tokens.css:678-688 の見出しコメントと @media ブロック）は中身がこの 1 件だけなので丸ごと消す。

### 2-3 名前が残る書類とコードの文を直す

| 場所 | 変更 |
|---|---|
| docs/adr/ADR-067-design-token-enforcement.md:56・:57・:64・:65・:95・:96 | 表の 6 行を消す |
| frontend/eslint.config.js:83・:185 | 例を `var(--input-width-qty)` → `var(--input-width-price)` |
| frontend/eslint.config.js:95・:197 | 例を `var(--table-col-min-width)` → `var(--min-width-input-sm)` |
| docs/specs/design-system/design.md:30 | 名付けの例を `--color-blue-700: #1d4ed8` → `--color-red-50: #fef2f2`、層1 の例 `--accent: var(--color-blue-700)` → `--color-error-bg: var(--color-red-50)`（実物 tokens.css:643） |
| docs/specs/design-system/design.md 末尾 | 今回の記録の節を足す（過去の記録 3306・3488・4102 などは書き換えない） |
| docs/specs/design-tokens-ssot/color/calendar/design.md:3 の後 | 「状態: 終了（2026-11-25 206b4104e で対象 calendars.config.ts が削除されたため）。表の色トークンは 2026-12 に削除」 |
| whatsapp-reproduction-spec.md:223 | 32px の行の `--size-avatar-sm / ` を消す |
| whatsapp-reproduction-spec.md:215・visual-language/design.md:136 | 例の後に「（`--toggle-height` は 2026-12 に削除）」を足す |
| frontend/src/pages/inbox/InboxPage.stories.tsx:6・:112 | 見本の説明文を実物に合わせる（:112 は `var(--karte-font-sec)` = 11px。見出しの実際の文字の大きさ。tokens.css:360） |
| frontend/src/pages/inbox/InboxPage.css:1105 | 注記の `（--size-avatar-sm）` → `（32px）`（注記は監査の対象外になるが名前を残さない） |

実物の値は frontend/src/pages/inbox/InboxPage.css:1369 `font-size: var(--karte-font-sec); /* 見本 .sec: 11px */` で確認済み。

## 3. 代替案と選んだ理由

| 案 | 内容 | 選ばない理由 |
|---|---|---|
| A 除外名に足す | 40 件を EXEMPT_NAMES に足す | 使わない部品が残り続け、監査が数を隠すだけになる |
| B 監査だけ直す | 数え方だけ直して消さない | 21 件残る（K1 不合格） |
| C（採用） | 数え方を直し、本当に使われない 21 件を消す | 使われているものは残り、使われないものだけ消える |

## 4. 影響範囲とリスク

- 画面: 消すのは使用 0 の定義だけ。K2・K3 で build CSS を比べて確かめる。
- 監査を呼ぶのは design-token-audit.yml:26 と frontend-check.yml:71 の 2 か所。どちらも終了コードは使わない（台本は常に 0）。
- check-new-tokens.js は追加だけを見るので削除では動かない。
- 頭の規則（2-1 の 3）は、`var(--event-color-${` のように頭を書いた場合だけ効く。今の src で当たるのは eventColors.ts:20 だけ（試験の ColorSwatchPicker.test.tsx:10 は 1 で外れる）。
- 予定の色 24 件は backend の正本と試験で守られており、今回は触らない（データの置き場は増やさない）。
- 戻し方: PR を revert する（DB・本番の設定に触らない）。

## 5. 範囲の外（今回は触らない・PO へ別に伝える）

- DataTable の列幅 `width: "96px"` 形の直書き 83 か所と、それを止める見張りが無いこと（recon.md）。
- schedule.css の値の二重定義（今回消す 2 件以外）。
- ADR-067 表の `--min-width-input-md`（定義なし）。
- 古い開いた PR #2884・#2911・#2895。

## 6. 維持の仕組み

- 守り手: 週次の .github/workflows/design-token-audit.yml（毎週月曜・Discord 通知）が frontend/scripts/check-unused-tokens.js を流す。合流前は審査役。
- 直した監査が毎週月曜に数え、1 件でも出れば Discord に知らせる（design-token-audit.yml・#5705 で届くことを確認済み）。
- 数え違い（試験の文字・組み立てた名前・見本ページ）は 2-1 で台本に入るため、同じ種類の誤りは再発しない。

## 7. 外部・過去事例の参照と我々への応用

- 外部事例: 該当なし（不要）。理由: 社内の台本の数え方と、社内のトークン定義の掃除であり、外部の数値で成否を決める内容ではない。成否は K1〜K6 の実測で決める。
- 過去事例（社内）: AY-2v（docs/specs/design-system/design.md:4101）は使用 0 のトークンを消し、build の CSS の前後比較で見た目が変わらないことを確かめた。今回の K3 は同じやり方を使う。AY-3b（docs/handoff/ay3b-toggle/recon.md:21）は --toggle-height を「書類で名指しされる」ため残したが、名指しは用途違いの例としての記述だけだったため、今回は書類に削除の注記を足して消す。

## 8. 設計審査（同一 AI による自己審査）

- 判定: APPROVE（設計合格）
- 根拠: 21 件すべて定義行を実物で確認（recon.md）。監査の直しは試作で 40→20→0 を実測。残す 20 件はそれぞれ使用元か CI の要求を file:line で示した。触るファイルと触らないファイルをカードで全部名指しする。
- 未解決: なし（見本の説明文の値は InboxPage.css:1369 で確認済み）。
- 設計合格は実装承認・マージ・本番反映の承認を兼ねない。
