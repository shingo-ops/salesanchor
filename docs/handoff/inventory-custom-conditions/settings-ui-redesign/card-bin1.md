---
mode: handoff
---
# 実装カード 便1: 在庫表の設定画面の作り直し（見た目と操作・金型3つ）

親: [design.md](./design.md)（全節）・[recon.md](./recon.md)

- 状態: カード作成済み（2026-12-23 Opus）。PO 実装承認済み（2026-12-23 チャットで「1」と「PRマージ、デプロイまで完走させてくれ」）。
- 担当: クラウドの Sonnet（実装）。Opus は審査・PR 作成・マージ判断。
- 区分: B（`frontend/` と `docs/` だけ。`migrations/`・`scripts/`・`backend/`・`.github/` は触らない）。

## 0. カード発行前チェック（docs/ai-agents/design-partner.md §5.5）

| 番号 | 項目 | 結果 |
|---|---|---|
| 1 | 記号はバッククォートで囲む | ○ |
| 2 | PR は ready で作る（Opus が作る） | ○（§6） |
| 3 | 報告の宛先（完了報告の本文に生出力を全文） | ○（§7） |
| 4 | 1便1目的（設定画面の作り直しだけ） | ○ |
| 5 | 起点の明示（origin/main から作り、設計の枝を取り込む） | ○（手順1） |
| 6 | PR 欄の書式 | ○（§6。PR は Opus） |
| 7 | 合格基準を出力まで縛る | ○（手順8） |
| 8 | 件数の停止には名前を出す手順を対で置く | ○（手順8） |
| 9 | 出力量に上限のないコマンドを使わない | ○ |
| 10 | 報告様式3点 | ○（§7） |
| 11 | 行番号を停止条件にしない | ○ |
| 12 | 停止は不可逆・本番影響のものだけ | ○（§4） |
| 13 | 委任文の定型4点 | ○（§4） |

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・04-worktree.md・05-pr.md。

基準: 設計の基準 origin/main 159380d66。行番号はその時点の目印。ずれていたら前後の文で探す。

## 1. 目的（利用者に見える変化）

design.md §1 の表のとおり。在庫表の設定パネルを、PO が決めた見本どおりにする。保存先・API・権限・サーバーは変えない。

## 2. 触るファイル（これ以外は触らない）

- `frontend/src/components/MultiSelect.tsx`・`MultiSelect.css`・`MultiSelect.stories.tsx`・`MultiSelect.test.tsx`
- `frontend/src/components/RemovableChips.tsx`・`RemovableChips.css`・`RemovableChips.stories.tsx`・`RemovableChips.test.tsx`（新規）
- `frontend/src/components/ChoiceCardGroup.tsx`・`ChoiceCardGroup.css`・`ChoiceCardGroup.stories.tsx`・`ChoiceCardGroup.test.tsx`
- `frontend/src/pages/inventory/InventoryPage.tsx`
- `frontend/src/pages/inventory/InventorySettingsPanel.tsx`・`InventoryConditionForm.tsx`（新規）。見た目の決まりが要るときだけ `InventorySettingsPanel.css`（新規・`var()` だけ）
- `frontend/src/pages/inventory/InventoryPage.settings.test.tsx`
- `frontend/src/locales/ja.json`・`frontend/src/locales/en.json`
- `docs/CC_UI_GOVERNANCE.md`（金型の目録の表に行を足す）

## 3. 作るものの決まり（design.md が正。食い違えば design.md に従い、報告する）

### 3-1. 金型

- A `MultiSelect` に `layout="picker"` を足す（design §3-2 A）。既存の `popover`・`inline`・`row` の動きと既定値は1文字も変えない。名前は今と同じく `allOptions ?? options` から引き、引けなければ値をそのまま出す。検索は名前の一部・大文字小文字を区別しない。並びは「選んだ物を先・その後に残り」、どちらも渡された順。開くたびに並びを作り直し、開いている間は並びを動かさない（押した行が目の前から消えないため）。一覧の高さは `MultiSelect.css` に新しいトークン `--comp-multiselect-picker-list-max-h` を置き、値は既存のトークンの `calc()` で作る（数値の直書き禁止）。testid: 開くボタン `${testId}-open`、検索 `${testId}-search`、決定 `${testId}-done`、行 `${testId}-option`。
- B `RemovableChips`（新規・design §3-2 B）。props: `items: {value: string; label: string}[]`・`maxVisible?: number`（既定3）・`onRemove(value)`・`removeLabel(label) => string`・`moreLabel(n) => string`・`testId?`。外すボタンは `Button` の `iconOnly`（`aria-label` は `removeLabel(label)`）と `icons-base` の `X`。
- C `ChoiceCardGroup` に `appearance?: "card" | "pill"`（既定 `"card"`）を足す（design §3-2 C）。`"pill"` は横並び・折り返し。中身は今と同じ fieldset と radio。
- 3つとも `.stories.tsx` に新しい形の見本を足し、`.test.tsx` に試験を足す（A: 検索で絞れる・選んだ物が上・決定で閉じる・既存3形の試験は全部そのまま緑。B: 5件で3件と「ほか2件」・×で `onRemove`。C: pill で選ぶと `onChange`）。
- `docs/CC_UI_GOVERNANCE.md` の「金型の目録」の後ろに、同じ形の表で `RemovableChips`・`MultiSelect（layout="picker"）`・`ChoiceCardGroup（appearance="pill"）` の3行を足す（見出し「在庫表の設定画面の作り直しで足したもの・settings-ui-redesign design §3-2」）。

### 3-2. 画面

- design §3-1 の表の金型だけで組む。生の `input`・`select`・`button`・色や寸法の直書き・文字の直書きは禁止（i18n は `t()`）。
- design §3-3: 一覧は `InventorySettingsPanel.tsx`、作る・直すは `InventoryConditionForm.tsx`。`saveSharedSettings`・`toggleSharedColumn`・`saveCondition` と状態（`sharedSettings`・`conditionDraft`・`editingConditionId`・`settingsError`）は `InventoryPage.tsx` に残し、引数で渡す。新しい保存先・写しを作らない。
- 設定パネルの中の画面の切り替えは `mode: "list" | "create" | "edit"` を `InventoryPage.tsx` の状態1つで持つ。パネルを閉じたら `"list"` に戻し、下書きを空にする。
- `Drawer` の題: 一覧 `inventory.settings.title`、作る `inventory.customConditions.createTitle`、直す `inventory.customConditions.editTitle`。作る・直すのときだけ `onBack`＋`backLabel`（`inventory.customConditions.back`）で一覧へ戻す。下の操作欄は `footer` に置く（一覧: 保存の結果の文。作る・直す: 案内文と「やめる」「この条件を保存」）。
- 権限の無い人（`canManageSettings` が偽）は、今と同じく `inventory.settings.sharedDescription` だけを出し、ほかは何も出さない。
- 保存できる規則・案内文・要約・保存後と消した後の文は design §4 のとおり。保存の規則は今の `draftHasFilter` と6件の上限に、「下限が上限より大きい」と「同じ名前（前後の空白を除いて比べる。直しているときは自分を除く）」を足す。
- 並べる順番は `ChoiceCardGroup appearance="pill"`。選択肢は「指定しない」（`inventory.customConditions.sortNone`・値は空文字）と `buildSortOptions(t)` の結果をそのまま使う（写さない）。
- 状態・仕入元は `MultiSelect layout="picker"` と、その下に `RemovableChips`。選択肢は今と同じ（状態 `conditionFacet`、仕入元 `supplierOptions`）。
- 保存した・消した文は、画面の状態1つ（例 `settingsNotice`）に入れて `footer` に出す。失敗のときは今の `settingsError` を出し、下書きを消さない。
- 翻訳キーは design §5 のとおり ja と en の両方に同じキーで足す。en の文は日本語の意味どおりの短い英語。既存キーは消さない。

## 4. 守ること

- 担当は sleep しない。
- ファイルの作成と編集は Write／Edit ツールで行い、ヒアドキュメントで書かない。
- フックや自動判定に止められたら、言い換えて再試行せず、止まった手順・最後のコマンド・理由の原文を報告して終える。
- 止まるのは次のときだけ: 本番への接続・DB への書き込み・マージ・`main` への push・`--force`・ファイルの削除が要るとき／design §3 の表に無い部品が要るとき／design.md と食い違うのに design.md どおりに作れないとき／§2 の表に無いファイルを直さないと試験や検査が通らないとき。
- 行番号のずれ・件数の食い違いは記録して続行し、報告に書く。
- 本番 DB・本番サーバーに接続しない。GO 記録に書かない。PR を作らない。マージしない。
- Bash に psql の語を書かない。commit 文は Write でファイルに書いて `git commit -F` で流す。git は1命令ずつ流す。
- new-worktree.sh が作った枝の名前のまま push する。別の名前の枝を作らない。
- 1つの発言は600文字以内にし、長い報告は番号付きの発言に分ける。

## 5. 手順

クラウドで行う。手順1 の `cd 取り出した場所` はクラウドがこのリポジトリを取り出した最上位の場所に読み替える。手順1 で new-worktree.sh が作った作業場所のパス（以下「作業場所」）を報告に書き、手順2 以降は毎回その作業場所へ cd してから流す。1手順1命令。パスは一字一句そのまま使う。

手順1 作業場所を作り、設計の枝を取り込む
    cd 取り出した場所 && git fetch origin
    cd 取り出した場所 && bash scripts/new-worktree.sh release/inventory-settings-ui-redesign
    cd 作業場所 && git merge --no-edit origin/release/inventory-settings-ui-redesign
    cd 作業場所 && git log -3 --oneline
    期待する出力: 作業場所のパスと、最新の commit に設計書（design.md・card-bin1.md）が入っていること。取り込みでぶつかったら BLOCKED: で止まる（停止）。

手順2 対象のファイルが設計の基準から変わっていないか確かめる
    cd 作業場所 && git diff --stat 159380d66 origin/main -- frontend/src/components/MultiSelect.tsx frontend/src/components/ChoiceCardGroup.tsx frontend/src/pages/inventory frontend/src/locales/ja.json frontend/src/locales/en.json docs/CC_UI_GOVERNANCE.md
    期待する出力: 空。差分があれば記録して続行し、報告に書く。

手順3 依存を入れる
    cd 作業場所/frontend && npm ci

手順4 §3-1 の金型3つを作り・直す。§3-2 の画面を作る。試験を書く。

手順5 試験と検査を流す
    cd 作業場所/frontend && npx vitest run src/components/MultiSelect.test.tsx src/components/RemovableChips.test.tsx src/components/ChoiceCardGroup.test.tsx src/pages/inventory
    期待する出力: 全部 passed。
    cd 作業場所/frontend && npx tsc --noEmit
    期待する出力: exit 0。
    cd 作業場所/frontend && npm run check:all
    期待する出力: exit 0。落ちたら直してやり直す。§2 の外を直さないと通らないときは停止。
    cd 作業場所 && BASE_SHA=159380d66 HEAD_SHA=HEAD node scripts/check-ui-governance.js
    期待する出力: 合格。新しい `ui-allow` は0件。
    cd 作業場所/frontend && npm run build
    期待する出力: exit 0。

手順6 試験の範囲を広げて、ほかの使い道が壊れていないか確かめる
    cd 作業場所 && git grep -l -e "MultiSelect" -e "ChoiceCardGroup" -- frontend/src
    cd 作業場所/frontend && npm run test:unit
    期待する出力: 全部 passed。落ちた試験があれば、名前と出力を報告に書く。今回の変更で落ちたものは直す。

手順7 commit
    cd 作業場所 && git add frontend/src docs/CC_UI_GOVERNANCE.md
    commit 文は Write でファイルに書き（1行目 `feat: redesign inventory settings drawer with picker, chips and pill choices`、末尾に `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`）、`git commit -F` で流す。active-work.d と `frontend/dist` は commit しない。
    cd 作業場所 && git log -1 --stat
    期待する出力: commit の番号と、§2 の表のファイルだけ。

手順8 差分の点検
    cd 作業場所 && git diff origin/main --numstat
    期待する出力: §2 の表のファイルと、設計の枝の docs だけ。表に無いファイルがあれば、その名前を報告に書いて止まる（停止）。削除の数（2列目）が大きいファイルは、名前と消えた行の要旨を報告に書く。

手順9 push（PR は作らない）
    cd 作業場所 && git push -u origin HEAD
    cd 作業場所 && git ls-remote origin release/inventory-settings-ui-redesign
    期待する出力: 手順7 の commit と同じ番号。

## 6. 受入条件（design.md §6）

| 基準 | 検証方法 |
|---|---|
| K1 列は1行ずつ `Toggle`。押すと `toggleSharedColumn` が呼ばれ保存される | `InventoryPage.settings.test.tsx` |
| K2 「新しい条件を作る」で作る画面になり、戻るで一覧に戻る | 同上 |
| K3 picker で検索・選んだ物が上・決定で閉じる | `MultiSelect.test.tsx` |
| K4 5件で札3件と「ほか2件」・×で外せる | `RemovableChips.test.tsx`＋設定の試験 |
| K5 名前が空・条件0・範囲が逆・同じ名前で保存できず理由が出る | 設定の試験（4通り） |
| K6 保存した条件が「カスタム条件」に出て効く | 既存の試験を緑のまま |
| K7 権限の無い人には説明文だけ | 既存の試験を緑のまま |
| K8 直書き0件 | `check:all`・`check-ui-governance.js` |
| K9 金型3つに見本と試験 | ファイル |
| K10 `backend/`・`migrations/` の変更0件 | 手順8 |

PR は Opus が手元で `scripts/gh-pr-create-safe.sh` を使い ready で作る。`対象ADR: ADR-144`、`区分: B`。

## 7. 報告

- 報告の冒頭に「本報告はカード 便1（在庫表の設定画面の作り直し）の実行結果である」と書く。
- 受領確認: 受け取ったら最初に「カード 便1 を受領」と1行書く。
- 完了報告に、手順1・2・5・6・7・8・9 の生出力を全文含める。枝の名前と push した commit の番号を書く。§6 の各行をどの試験で確かめたかの表を書く。
- 止まったときは「止まった手順の番号／最後に実行したコマンド／止まった理由」と生出力を書いて終える。
- 最後の行に `DONE`、止まったら `BLOCKED: 理由`、判断が要るなら `NEEDS_DECISION: 内容` と書く。

END OF CARD
