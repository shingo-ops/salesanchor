# recon: PC受信箱のヘッダーに「新規リード」入口を追加する

> この文書は何か: 受信箱の上部に「新規リード」ボタンを足す前に、今の作りを行番号つきで調べた記録。

- 調査: 2026-12-22 Claude Opus（設計担当）
- 基準: `origin/main` 688151038（#5935 合流後）。worktree `release/inbox-new-lead-entry-design` で読んだ。

## 1. PO の言葉（原文）

出典: Codex の会話記録 `~/.codex/sessions/2026/12/20/rollout-2026-12-20T21-28-09-01a2936c-7790-71a2-9c08-16a063969a7c.jsonl`（利用者発言、2026-12-20T12:28Z）。

- 「理解した、リードを手動で作成する機能も付けておきたい、受信箱にリードを作成する機能をヘッダーアクションに付けたいが、現状、新規リードを作成する機能はセールスアンカーに備わっているか？」
- 「新規作成の入口は現在どこにある？受信箱のヘッダーアクションに追加もしくは移動させたい」
- 「まず入口をPC画面の受信箱のヘッダーアクションに追加、追加が完了したらwhatsappの1. 受信箱で対象のお客さんを開き、「専用グループを作成」を押す / …（8段）… →これを実現するための実装をする」
- 2026-12-22 本セッションで PO が「1」（12/20 の決定を設計書に書き写し、新規リード入口の設計から作る）を選択。同日「PRマージ、デプロイまで完走させてくれ」。

## 2. 既存 ADR の検索結果

- `docs/adr/FEATURE-INDEX.md:40` リード → ADR-015（リード管理）／ADR-119（lead_channels）ほか。手でリードを作る道は既にある。
- `docs/adr/FEATURE-INDEX.md:43` 受信箱 → ADR-108／ADR-1086 ほか。ヘッダーの操作行を決めた ADR は無い（`git grep -il headerAction docs/adr` は ADR-067 のみ。ADR-067 はデザイントークン強制）。
- `docs/adr/FEATURE-INDEX.md:39` 会社は ADR-097 で「手で作る道は撤去」。本件はリード（会社ではない）なので対象外。
- ADR-122（新規作成は Modal・編集は Drawer）: `frontend/src/pages/leads/LeadsPage.tsx:9`。
- ADR-027（i18n）・ADR-144（金型）・ADR-1054（書込成功で合図＝キャッシュ無効化）。

## 3. 今の作り

### 3-1. リードの新規作成（リード画面だけにある）

- 入口ボタン: `frontend/src/pages/leads/LeadsPage.tsx:291-293`（`hasPermission("leads.create")` のときだけ表示・`t("leads.newLead")`）。
- 入力の形: `frontend/src/pages/leads/LeadsPage.tsx:74-97`（`CreateFormState`・`emptyCreateForm`、15項目）。
- 保存: `frontend/src/pages/leads/LeadsPage.tsx:164-192`（`api.post("/leads", …)` → 閉じる → `invalidate(["leads"])`。失敗はページ上部の `error-message`、`:296`）。
- 画面: `frontend/src/pages/leads/LeadsPage.tsx:298-422`（`Modal` 金型・`TextFieldControl`・`Select`・`ChannelTypeCombobox`・`CountryCombobox`・`TextareaControl`・`Button`）。
- 試験: `frontend/src/pages/leads/LeadsPage.statusSave.test.tsx:99` が `ja.leads.newLead` のボタンを押して作成ダイアログを開く。
- 文言: `frontend/src/locales/ja.json:1008` `"newLead": "新規登録"`、`:1010` `"newLeadTitle": "新規リード登録"`（en も同じ行）。

### 3-2. 受信箱のヘッダー

- 操作行: `frontend/src/pages/inbox/InboxPage.tsx:86-116`（テンプレート・FAQ は `Button variant="ghost" size="md"`＋`data-tooltip`、設定は `icon-btn`）。
- PC・タブレットだけ出す: `frontend/src/pages/inbox/InboxPage.tsx:84`（`showHeaderActions = !isMobile`）。スマホ幅では出ない。
- 受信箱は権限の hook をまだ使っていない（`grep usePermissions frontend/src/pages/inbox/InboxPage.tsx` 0件）。

### 3-3. 作ったリードが受信箱に出るか

- 会話一覧は `meta_messages` から作る: `backend/app/routers/meta_inbox.py:872-875`（`/conversations`）、本文の SQL は `FROM meta_messages mm WHERE mm.tenant_id = :tenant_id`（同ファイル 940・953 行付近）。
- 【事実】メッセージが1件も無いリードは会話一覧に出ない。手で作ったリードも同じ。本件はこの動きを変えない。

### 3-4. 見張り

- `frontend/tests-e2e/visual-language/inbox-page-no-vertical-overflow.spec.ts`: 受信箱の縦横はみ出し 0px を CI（768px・1280px）で確かめる。ボタンを1つ足したときの崩れはここで捕まる。

## 4. 未確認

- 768px 幅で4つ目のボタンを足したときに横にはみ出すか: 実装後の CI 画面検査で確かめる。
