# recon: 在庫表の設定画面の作り直し（見た目と操作）

> この文書は何か（専門用語なしの1行）: 在庫表の設定画面をPOが選んだ見本どおりに作り直すため、今の画面と使える部品を実物で確かめた記録。

- 親: [在庫表の会社共通表示設定とカスタム条件 design.md](../design.md)（同じテーマの延長。保存先・権限・API は変えない）
- 設計: [design.md](./design.md)
- 見本（PO 採用済み）: claude.ai の画面見本「在庫表の設定画面 改善案」（一覧・新しい条件を作る・「選択」を押した後の3枚）
- 区分: 既存の在庫管理テーマの延長（STANDARD-WORKFLOW §1.8）。見た目と操作だけを変える。

## 1. PO の決定（2026-12-22〜23 のチャット）

- 見本の見た目と操作を採用する（「このUI/UXを採用する」「その他UI/UXはこれで決定」）。
- 「新しい条件を作る」は設定パネル全体を切り替え、左上の戻る矢印で一覧へ戻る。
- 状態と仕入元は1行にたたみ、「選択」で検索つきの一覧を開き、「決定」で閉じる。選んだ物は一覧の上に来る。一覧は高さを決めて中で動かす。
- 選んだ物は外せる札で3件まで見せ、残りは「ほか◯件」とまとめる。
- 見出しの横は「（複数選択可）」。何も選んでいない入力欄には文字を出さない。
- 金型の新規登録を含めて作り方の設計書を書く（PO「1」）。実装の承認はまだ無い。

## 2. 今の画面の実物（origin/main 159380d66）

| 観点 | 実物 |
|---|---|
| 設定パネル全体 | `/Users/tanizawashingo/worktrees/salesanchor/release-inventory-settings-ui-redesign/frontend/src/pages/inventory/InventoryPage.tsx:497-523` は `Drawer` の中に説明文・列のチェック欄・条件の入力欄・保存済み条件の行を縦に並べる。 |
| 権限の無い人 | 同 `:499-500` は説明文だけを出し、`canManageSettings`（`:174`、`inventory.settings.manage`）が真のときだけ編集部品を出す。 |
| 列の切り替え | 同 `:501-503` は `HIDEABLE_COLUMNS`（`:105-107`、7列）を `Checkbox` で並べ、押すとすぐ `toggleSharedColumn`（`:441-446`）が保存する。 |
| 条件の入力 | 同 `:505-512` は `TextFieldControl`（名前）、`ContentToolbarRange` 2つ（単価・数量）、`MultiSelect` 2つ（状態・仕入元、どちらも既定の浮かぶ形）、`SelectControl`（並び替え）、保存の `Button` を使う。 |
| 保存できる条件 | 同 `:478-480` は単価・数量・並び替え・状態・仕入元のどれか1つで真。保存ボタン（`:512`）は名前が空・条件0・新規で6件以上のとき押せない。 |
| 保存の処理 | 同 `:430-440` `saveSharedSettings` は PUT `/inventory/shared-settings` に設定全体を送り、失敗時は `common.saveError` を出す。成功の表示は無い。 |
| 条件の行 | 同 `:513-519` は名前と「編集」「削除」の `Button`。削除は確認なしですぐ保存する。 |
| 並び替えの選択肢 | `/Users/tanizawashingo/worktrees/salesanchor/release-inventory-settings-ui-redesign/frontend/src/pages/inventory/InventoryToolbar.tsx:28-32` `buildSortOptions` は3つ（`unit_price:asc` 価格が安い順／`quantity:desc` 在庫が多い順／`offered_at:desc` 投稿が新しい）。 |
| 状態・仕入元の選択肢 | `InventoryPage.tsx:260-262` は在庫一覧の返事の `suppliers`・`conditions` を選択肢にする。返事側 `/Users/tanizawashingo/worktrees/salesanchor/release-inventory-settings-ui-redesign/backend/app/routers/inventory_offers.py:306` は絞り込み前の行（`rows_x`/`rows_xp`）から作る。今の在庫に無い仕入元は選択肢に出ない。 |
| サーバーの検査 | `/Users/tanizawashingo/worktrees/salesanchor/release-inventory-settings-ui-redesign/backend/app/schemas/inventory_settings.py:35-36` は単価・数量・並び替え・状態・仕入元のどれも無い条件を拒否する。並び替えだけの条件は通る。 |
| 既存の試験 | `/Users/tanizawashingo/worktrees/salesanchor/release-inventory-settings-ui-redesign/frontend/src/pages/inventory/InventoryPage.settings.test.tsx:50-93` は権限なしで編集部品が無いこと・保存・削除を確かめる。 |

## 3. 使える金型（origin/main の `frontend/src/components/`）

| 見本の部分 | 使える金型 | 実物 |
|---|---|---|
| 戻る矢印つきの切り替え | `Drawer` の `onBack`/`backLabel` | `frontend/src/components/Drawer.tsx:11,49-55,149-157`。両方渡すと題の左に戻るボタンが出る。 |
| 下の操作欄 | `Drawer` の `footer` | `Drawer.tsx:38,195-196` |
| 列のスイッチ | `Toggle` | `frontend/src/components/Toggle.tsx:12-19`（checked・onCheckedChange・disabled・aria-label） |
| 「全員に反映」の注意 | `Callout` | `frontend/src/components/Callout.tsx:4,15-24`（warning/info・title・children） |
| 名前・単価・数量 | `TextFieldControl`・`ContentToolbarRange` | 今の画面と同じ（`InventoryPage.tsx:506-508`） |
| 条件の行 | `ListRow` | `frontend/src/components/ListRow.tsx:17-34`（title・subtitle・onClick・右側の補助）。ただし右端に削除ボタンを置く口は無い。 |
| ボタン | `Button`・`IconToggleButton` | 既存 |
| 複数選択 | `MultiSelect` | `frontend/src/components/MultiSelect.tsx:41-69`。layout は popover / inline / row の3つ。**検索欄・選んだ物を上に寄せる・外せる札・「決定」ボタンは無い**。 |
| 1つ選ぶ横並び | `SegmentedToggle` | `frontend/src/components/SegmentedToggle.tsx:2,24`。**2〜3個のアイコンだけ**で、文字の選択肢4つ（指定しない＋3つ）は置けない。 |
| 1つ選ぶカード | `ChoiceCardGroup` | `frontend/src/components/ChoiceCardGroup.tsx:1-40`。縦並びのカードだけ。横に並ぶ小さな丸ボタンの形は無い。 |
| 外せる札 | 該当なし | `Badge`（`frontend/src/components/Badge.tsx:16-36`）は表示だけで、外すボタンを持たない。 |

## 4. 規則（関係する ADR・決まり）

- ADR 検索: `git grep -il "MultiSelect\|カスタム条件\|inventory_custom_conditions\|チップ\|chip" -- docs/adr` → ADR-1014・ADR-1019 だけ（どちらも一覧の中身の規則で、設定画面の見た目は決めていない）。`docs/adr/FEATURE-INDEX.md:23` の在庫の行は ADR-099／093／014／1014／143／1066／158（データの規則）。
- [ADR-144](../../../adr/ADR-144-ui-component-governance.md) と `docs/CC_UI_GOVERNANCE.md`: 金型が無ければ止まって PO 許可 → `Xxx.tsx`＋`Xxx.css`（var() だけ）＋`Xxx.stories.tsx` で登録。生の input/select/checkbox/radio 禁止。
- [ADR-067](../../../adr/ADR-067-design-token-enforcement.md): 色・寸法の直書き禁止（トークンだけ）。
- [ADR-027](../../../adr/ADR-027-ui-internationalization.md): 画面の文字はすべて `t()`。ja/en は同じキー。

## 5. 未確認

- 本番の仕入元と状態の実際の数は数えていない。見本は仕入元60・状態16で作った。設計は件数に依らない作り（検索＋高さを決めた一覧）にするので、数は設計の合否に効かない。

## 維持の仕組み

- 守り手: `scripts/check-ui-governance.js`（生部品・色の直書き）、`frontend/src/pages/inventory/InventoryPage.settings.test.tsx`、新しい金型の `*.test.tsx`。
- 対象: 金型外の直書き、文字の直書き、権限の無い人に編集部品が出ること。
