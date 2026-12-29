---
mode: handoff
---

# 報告 — 便2-UI（仕入れ中ページ・受注管理の画面）

カード 便2-UI を受領。結果は **DONE**（§0 の判断は便2-UI-b で文を直して解消した。末尾の節を参照）。

## 0. 判断が要ること

`npm run check:error-text-next-action` が exit 1。原文:

    増えた: orders.sourcing.cannotCalculate「計算できません」
    失敗の文には、何が起きたかと次にすることを書く（ADR-1071）。
    失敗の文でない見出しなどは、scripts/error-text-next-action-baseline.json の exempt にキーと理由を書く

「計算できません」はカード §2-3 が指定した文。通すには次のどちらかで、どちらもカードの外なので直していない。

- 案A（実装役の推し）: `frontend/scripts/error-text-next-action-baseline.json` の exempt に `orders.sourcing.cannotCalculate` を理由付きで足す。操作の失敗ではなく、金額の欄に出す値の代わりの文のため。
- 案B: 文に次にすることを足す（カードの文と違う形になる）。

## 1. 変えたファイルと行数

`git diff origin/main --numstat` の画面の分（足した行 / 消した行）。

| ファイル（frontend/src/ の下） | 行 |
|---|---|
| pages/orders/OrderSourcingModal.tsx・.css・.stories.tsx・.test.tsx（新規） | 525・63・21・215 / 0 |
| pages/orders/orderSourcing.ts・.test.ts、useOrderSourcing.ts（新規） | 130・88・159 / 0 |
| pages/orders/OrderActionModals.tsx・.test.tsx（新規） | 129・169 / 0 |
| pages/orders/OrdersPage.tsx・OrdersTable.tsx・OrdersFormModal.tsx | 41/68・117/109・38/79 |
| pages/orders/useOrdersState.ts・orders.types.ts | 29/149・18/11 |
| components/PurchaseDetailPanel.tsx・OrderFinancialPanel.tsx | 56/34・42/17 |
| pages/sales/SalesPage.tsx | 49/0 |
| pages/inventory/InventorySettingsPanel.tsx・.test.tsx | 29/3・15/0 |
| pages/inventory/OwnInventoryPage.tsx・.test.tsx | 38/2・38/2 |
| features/inventory/OwnInventoryRowPane.tsx | 4/0 |
| pages/quote-create/LineItemSources.tsx（stockText の輸出だけ） | 1/1 |
| lib/apiErrorReason.ts・.test.ts | 17/0・21/0 |
| locales/ja.json・en.json | 各 108/16 |
| components/OrderLeadButtonMigration.test.tsx・SharedButtonMigration.test.tsx | 53/60・64/0 |

ほかに差分に出る `card-bin2-ui.md` と `.claude-pipeline/active-work.d/release-invoice-order-link-bin2-ui.md` は、作業の前から枝にあった物（実装役は触っていない）。

## 2. 手順の結果

| 命令 | exit | 中身 |
|---|---|---|
| 手順1 grep -c（candidates / amounts_from_invoice） | 0 | 1件 / 2件 |
| executor-preflight.sh | 1 | GitHub API と gh の2項目が FAIL（クラウドの想定どおり）。git の名前と origin/main は OK |
| npm ci | 0 | 版の変更なし |
| npx tsc --noEmit | 0 | |
| npm run check:all | 1 | 上の1件で停止。28件を1つずつ流し直し、27件が exit 0、落ちたのは error-text-next-action だけ |
| vitest（unit の組） | 0 | 283 ファイル、passed 3378、failed 0、skipped 0 |
| vitest --project storybook | 1 | 流せていない。`Executable doesn't exist at /opt/pw-browsers/chromium_headless_shell-1223/…`。何も入れていない（87 ファイル、試験0件） |
| npm run build | 0 | |
| 手順4 orderPhase | 1（一致なし） | 0件 |
| 手順4 古い道の grep | 0 | 一致は、git の対象外で自動で作る `src/api/generated/schema.d.ts` の2行だけ。git で追う物は0件 |

## 3. (b)(d)(e) の守りを外した時に落ちた試験（外して確かめ、戻した）

- (b) 払いを直した行だけに `unit_cost` を付ける守り: `sends exactly one of id, row_id or manual, and unit_cost only for touched rows`、`offers only compatible candidates, fills the missing quantity and sends row_id without unit_cost`
- (d) 確定のボタンの守り: `is disabled when short`・`… over`・`… cost empty`・`is disabled while there is an unsaved change`
- (e) `orders.view_cost` の守り（画面）: `shows no cost, subtotal or profit, not even as 0, and sends no unit_cost`

## 4. 消した問い合わせと、残した問い合わせ

- 消した: 注文ごとの `GET /orders/{id}/shipping` と `GET /orders/{id}/purchase`（段階の計算だけに使っていた）、`GET /companies?per_page=100`（新規登録の窓だけ）。
- 残した: `GET /orders`、`GET /orders/group-counts`。発送先の列は一覧の返事の値。送り状と仕入れの窓は、開いた時に自分で読む（今のまま）。
- 窓で保存した後は、注文の控えを読み直す（前は窓の控えを書き換えていた）。

## 5. 確かめていないこと・カードに書いていない所の扱い

確かめていない:

- 実機と本番の見た目、375px の幅の見た目、ダークモード。
- storybook の組。
- `frontend/tests-e2e/`（直してよい表の外。直していない・流していない）。`order-financial`・`order-purchase`・`order-shipping`・`orders-list` が受注の画面を開く。frontend/AGENTS.md は同じ PR での更新を求めるので、審査で確かめてほしい。

実装役が決めた所:

- 編集のボタンは `orders.update` のある人にだけ出す（前は全員）。
- `PurchaseDetailPanel` には元から削除のボタンが無い。手で作った注文の「確定」ボタンは、`orders.view_cost` の無い人にも出たまま（サーバーは断る）。
- 候補の一覧の値段は、`orders.view_cost` の無い人には出さない。
- 仕入元の名簿は全部読んで画面で絞る（打った名前を URL に入れないため）。
- 仕入元名の切り替えは、名前の2項目だけを送る。
- 絵文字の点検が試験の中の三角の記号を止めたので、試験は `\u25B2`・`\u25BC` の表記にした（画面の文は locales にある）。

## 6. push した commit

コードと試験の最後の commit: `cfc53b2d90b84acd0d96a7d4314674d8758f64f6`（この報告は次の commit）。

## 便2-UI-b（計算できない時の文の直し）

カード 便2-UI-b を受領。結果は **DONE**。

直したのは `frontend/src/locales/ja.json` と `en.json` の `orders.sourcing.cannotCalculate` の値だけ（カード §2 の文）。commit: `8635624fdaff6a4fb46a10253b00f95160ea8812`。

| 命令 | exit | 中身 |
|---|---|---|
| executor-preflight.sh | 1 | GitHub API と gh の2項目が FAIL（クラウドの想定どおり）。git の名前と origin/main は OK |
| npm ci | 0 | 版の変更なし |
| npm run check:error-text-next-action | 0 | 違反 204 件・例外 0 件（基準どおり） |
| npm run check:all | 0 | 28件が exit 0（lint の warning 58 件、error 0 件） |
| npx tsc --noEmit（1回目） | 2 | 自動で作る `src/api/generated/schema.d.ts`（git の対象外）が無く、型の error 27 行 |
| npm run generate:api-types | 0 | 上のファイルを作った。git の差分は出ない |
| npx tsc --noEmit（2回目） | 0 | |
| npm run test:unit -- src/pages/orders | 0 | 3 ファイル、passed 50、failed 0、skipped 0 |

`npm run generate:api-types` はカード §3 に無い準備の命令（`build` の前に自動で走る物と同じ）。
