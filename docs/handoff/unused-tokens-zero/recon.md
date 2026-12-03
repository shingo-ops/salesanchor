# recon: 未使用デザイントークン 40件 → 0件

- 基準: origin/main 31942f198c8122859f64249b01357be8c4210a88（2026-12-03 fetch 後）
- 生の証拠: /tmp/CC報告ファイル/unused-tokens/（classify-v2.md・detail1〜13.txt・refs21.txt・exact-lines.txt・proto-run2.txt）
- 試作: 設計担当の scratchpad の proto2.js（監査台本の写しに下の「監査の直し」を当てたもの）

## 既存 ADR の検索結果

| ADR | 該当箇所 | 今回との関係 |
|---|---|---|
| ADR-073 デザインシステム KGI 採点 | docs/adr/ADR-073-design-system-kgi-rubric.md:24・:63 | 「`npm run audit:unused-tokens` の出力が 0件」を求める（今回のゴールの根拠） |
| ADR-067 デザイントークン強制 | docs/adr/ADR-067-design-token-enforcement.md の部品トークン表（:50・:51 ほか 6 行） | 消すトークン 6 件の名前が表に残る。`--min-width-input-md`（:48）は定義が無い古い行（今回は記録のみ） |
| ADR-125 FedEx 見積の色 | frontend/src/index.css:159・:375 の注記 | `--color-*` 6 件の出どころ。今は使用 0 |

## 監査の仕組み（実物）

- 台本: frontend/scripts/check-unused-tokens.js:27（対象拡張子 .css .tsx .ts）・:30-33（除外の頭）・:38-47（除外名）・:60-71（ファイル集め）・:88-95（`var(--x` を使用と数える）・:120（常に終了 0）
- 呼び出し: .github/workflows/design-token-audit.yml:26（週次・Discord 通知）・.github/workflows/frontend-check.yml:71
- 関連の CI: frontend/scripts/check-color-token-sync.js（index.css の色と見本ページ COLOR_TOKENS の一致）・backend/tests/test_event_colors_tokens.py:26・:33（予定の色 24 件の一致）・frontend/scripts/check-new-tokens.js（追加の検出のみ・削除は対象外）・eslint.config.js（style の数値直書き）

## 40 件の分類（実測）

### A 使われているのに監査が数え違える 20 件 → 残す

- `--event-color-*` 18 件（frontend/src/tokens.css:652-675）: frontend/src/pages/schedule/eventColors.ts:20 が `var(--event-color-${key})` で名前を組み立てて使う。正本は backend/app/services/event_colors.py の 24 色で、backend/tests/test_event_colors_tokens.py が tokens.css の 24 件一致を検査する。監査は試験ファイル（ColorSwatchPicker.test.tsx:10 など）の文字も使用に数えるため 6 色だけ使用扱いになる。
- `--bg-disabled`（frontend/src/index.css:149・:364）・`--accent-bg`（:156・:372）: 画面での使用は 0。見本ページ frontend/src/pages/design-system/DesignSystemPage.tsx:34・:44 の一覧に載り、:72 で `var(${t.name})` として描かれる。check-color-token-sync.js は index.css に在る色が見本に載っていることを求める（片方だけ消すと落ちる）。AY-2v 記録 docs/specs/design-system/design.md:4101 で残す判断済み。

### B 削除する 21 件（定義行はすべて実測）

| トークン | 定義行 | 他の場所の名前 |
|---|---|---|
| --space-9 | frontend/src/tokens.css:81 | なし |
| --size-avatar-sm | frontend/src/tokens.css:272 | whatsapp-reproduction-spec.md:223、InboxPage.css:1105（注記） |
| --toggle-height | frontend/src/tokens.css:324 | whatsapp-reproduction-spec.md:215、visual-language/design.md:136（どちらも「用途違いを拾う例」） |
| --inbox-panel-group-heading-size | frontend/src/tokens.css:343 | InboxPage.stories.tsx:6・:112（見本の説明文） |
| --schedule-allday-row-h | frontend/src/tokens.css:402・:685 | なし（:685 は :683-687 の @media の唯一の中身） |
| --schedule-cell-border | frontend/src/tokens.css:432、frontend/src/pages/schedule.css:10 | なし |
| --schedule-control-border | frontend/src/tokens.css:438、frontend/src/pages/schedule.css:17 | なし |
| --input-width-qty | frontend/src/tokens.css:481 | ADR-067 表、eslint.config.js:83・:185 |
| --input-width-product-name | frontend/src/tokens.css:482 | design.md:3306（記録） |
| --table-col-product-name-min-w | frontend/src/tokens.css:483 | なし |
| --input-width-weight | frontend/src/tokens.css:484 | ADR-067 表、design.md:3308・:3488（記録） |
| --table-min-width-base | frontend/src/tokens.css:492 | ADR-067 表 |
| --table-col-min-width | frontend/src/tokens.css:493 | ADR-067 表、eslint.config.js:95・:197 |
| --modal-commission-w | frontend/src/tokens.css:512 | ADR-067 表 |
| --modal-detail-max-w | frontend/src/tokens.css:513 | ADR-067 表 |
| --color-blue-700 | frontend/src/index.css:160・:376 | docs/specs/design-system/design.md:30-31（名付けの例） |
| --color-gray-100 | frontend/src/index.css:161・:377 | calendar 仕様・design.md:71-77・:157 |
| --color-gray-600 | frontend/src/index.css:162・:378 | 同上 |
| --color-red-700 | frontend/src/index.css:164・:380 | 同上 |
| --color-amber-800 | frontend/src/index.css:165・:381 | 同上 |
| --color-border-subtle | frontend/src/index.css:166・:382 | 同上 |

- 21 件目の `--inbox-panel-group-heading-size` は、監査が見本（stories）の説明文 `var(--inbox-panel-group-heading-size)` を使用と数えていたため 40 件に出ていなかった。実際の CSS での使用は 0。
- `--color-red-50`（index.css:163・:379）は使用 1 件のため残す。
- 使われなくなった変更: 7ba5f9e9d（11/19 請求書作り直し）・4a2adda0d（11/20 見積作り直し）・7a2f39c20（発注ページ削除）・ff9d6601a（6/9 小窓の標準化）・206b4104e（11/25 予定の種類を表へ。calendars.config.ts 66 行を削除）。

## 監査の直しの試作（実測）

- 直した監査を今の main の写しに流すと 20 件（--inbox-panel-group-heading-size は見本の説明文に名前があるため数えられる）。21 件を消し文を直した写しでは「未使用トークンはありません」（2026-12-03 設計担当が scratchpad の写しで実測）。
- 直し 4 点: 試験ファイル（*.test.ts/tsx）を数えない・コメントを除いてから数える・`var(--頭-${` の形は頭で始まる全トークンを使用扱い・見本ページの `name: "--x"` を使用扱い。
- 見本（stories）は数え続ける（`--story-width-sm` が見本でだけ正しく使われるため）。

## 範囲の外（記録のみ）

- DataTable の列幅 `width: "96px"` 形の直書きが frontend/src（試験・見本を除く）に 83 か所（detail8.txt:78）。例 frontend/src/pages/quote-create/LineItemsTable.tsx:80・:146・:168・:198・:220・:231。eslint の Phase 5 規則は style の数値だけを見るため止めていない。
- frontend/src/pages/schedule.css:6-22 が tokens.css の値を約 12 件二重に定義（今回消すのは 2 件だけ）。
- ADR-067 表の `--min-width-input-md`（定義なし）。
- 開いたままの古い PR #2884・#2911・#2895 が同じファイルに触れる。
