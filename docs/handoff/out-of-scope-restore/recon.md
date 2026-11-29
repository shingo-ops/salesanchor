# recon: 受信箱の「対象外」— 既存顧客の確認・アーカイブ表示・戻す道

- 作成: 2026-11-30（Opus・設計担当）
- 基準: `origin/main` = `ae739b855`（worktree `release/out-of-scope-restore`）
- 既存 ADR の検索: `git grep -i -E "out_of_scope|対象外" docs/adr/` と `docs/adr/FEATURE-INDEX.md`。関係するのは ADR-1091（既存顧客は 3 条件で自動）・ADR-109（段階の内部の名前）・ADR-027（i18n）・ADR-144（UI 金型）。対象外を扱う ADR は無い。

## 1. PO の言葉（チャット原文）

- 2026-11-29 対象外の穴を直すテーマに「1」。
- 既存顧客に対象外を押したときの形の選択肢「止めずに確認を出す」に「3,併せて対象外に移動した後に戻す道も残せるか？」
- 2026-11-30 戻した後の段階の選択肢「条件で決める（3 つがそろえば自動で既存顧客、そろわなければリード）」に「1」。

## 2. 観測した事実（file:line は worktree `ae739b855`）

### 2-1. 対象外を押したとき

- `frontend/src/pages/inbox/useInboxState.ts:1047-1056` `handleExclude`: 確認なしで `PATCH /leads/{id} {status:"out_of_scope"}` を送り、一覧から行を消す。
- `frontend/src/pages/inbox/useInboxState.ts:1105-1111` `handleBulkExclude`: 選んだ全員に同じ PATCH を確認なしで送る。
- 削除は `window.confirm` で聞く（`frontend/src/pages/inbox/useInboxState.ts:1058-1067`・`:1113-1120`）。対象外は聞かない。
- 押せる所: PC の会話の上のメニュー `frontend/src/pages/inbox/InboxMessageThread.tsx:501-505`、PC の一括 `frontend/src/pages/inbox/InboxConversationList.tsx:138-140`、スマホの長押しメニュー `frontend/src/pages/inbox/InboxConversationListMobile.tsx:53-56`、スマホの一括 `frontend/src/pages/inbox/InboxConversationListMobile.tsx:161-163`。どれも同じ `handleExclude` / `handleBulkExclude` を呼ぶ（`frontend/src/pages/inbox/InboxPage.tsx:142`・`:154`・`:208`）。
- サーバー `backend/app/routers/leads.py:544-552`: 既存顧客「へ」手で変えるのは 422。既存顧客「から」他へ変えるのは通す（ADR-1091 What 6 の「自動で戻さない」と、手で外すのを禁じない設計）。

### 2-2. 対象外にした人がどこに出るか

- `frontend/src/pages/inbox/inbox.types.ts:26` アーカイブのタブの段階は `["lost","lead_out_of_scope","negotiating_out_of_scope"]`。いまの名前 `out_of_scope` が入っていない。
- 段階の正本 `frontend/src/constants/leadStatus.ts:16` と `backend/app/schemas/lead.py:39` は `out_of_scope` だけを持つ。`lead_out_of_scope`・`negotiating_out_of_scope` は ADR-109 より前の古い名前。
- `frontend/src/pages/inbox/useInboxState.ts:753-758` タブは一覧を段階で絞るだけ。よって対象外の人は「すべて」タブにだけ出る。
- `frontend/src/pages/inbox/inbox.types.ts:37` 未返信の絞り込みから外す段階も同じ古い名前。対象外の人が未返信に出てしまう。
- 一覧の窓口 `backend/app/routers/meta_inbox.py:871-` は段階で絞らず `l.status AS lead_status` を返す（全段階が届く）。

### 2-3. 戻す道

- 受信箱の画面の部品に、対象外から戻すボタンは無い。`git grep -n "out_of_scope" frontend/src` で出る行は、§2-2 の 2 行・送る値（`frontend/src/pages/inbox/useInboxState.ts:1051`・`:1107`）・段階の正本（`frontend/src/constants/leadStatus.ts:16`）・注釈（`frontend/src/pages/inbox/InboxKartePanel.tsx:385`）・試験（`frontend/src/pages/inbox/karteLayout.test.ts:57`・`frontend/src/pages/inbox/InboxKartePanel.actionBar.test.tsx:65`）・表示の定義（`frontend/src/utils/statusPresentation.ts:70-72`）・言葉（`frontend/src/locales/ja.json:1114`・`:1128` と en の同じ行）・見た目（`frontend/src/pages-layout.css:435`）。どれも戻す操作ではない（審査 L2）。
- リードの編集画面は段階を手で選べる（`MANUAL_LEAD_STATUS_CODES`・`frontend/src/constants/leadStatus.ts`）。対象外から「リード」に戻しても 3 条件は確かめ直さない（`backend/app/routers/leads.py:494-776` の `update_lead` は `promote_lead_if_customer` を呼ばない）。
- 3 条件の判定は `backend/app/services/customer_conversion.py:75-148` `promote_lead_if_customer` の 1 か所。SAVEPOINT の中で確かめ、そろえば `existing_customer` にし、監査記録 `auto_convert` を残す。失敗しても呼び元は止めない。

### 2-4. 本番の数（読み取り専用の鍵・2026-11-30）

| テナント | 段階 | 人数 |
|---|---|---|
| 001 | lost | 319 |
| 001 | existing_customer | 151 |
| 001 | lead | 2 |
| 004 | lead | 56 |
| 006 | lead | 2 |

- 003・005 は 0 行。`out_of_scope`・古い 2 つの名前の人は全テナントで 0 人。
- 監査記録（テナント 001・leads）: 既存顧客から他の段階へ変えた記録は 0 件。対象外へ変えた記録も 0 件（前のセッションで数えた）。
- よって、今回の変更でいまの人の段階は 1 人も変わらない。

### 2-5. 使える金型

- 確認の画面: `frontend/src/components/ConfirmModal.tsx`（`danger`・`confirmLoading` あり）。受信箱でも商談化の確認に使っている（`frontend/src/pages/inbox/InboxKartePanel.tsx:15`・`:282`）。
- 絵: `frontend/src/constants/icons.tsx:355-371` `INBOX_ACTION_ICONS`。戻す絵は未登録。heroicons solid の取り込み（`frontend/src/constants/icons.tsx:32-54`）に `ArrowUturnLeftIcon` を足せば登録できる。

### 2-6. 触らない範囲の根拠

- 受信箱のスマホ幅の画面は Android 側の担当（PO 2026-11-12）。`frontend/src/pages/inbox/InboxConversationListMobile.tsx`・`frontend/src/pages/inbox/InboxThreadHeaderMobile.tsx` は変えない。ただし確認の画面は `frontend/src/pages/inbox/useInboxState.ts` と `frontend/src/pages/inbox/InboxPage.tsx` に置くので、スマホで押しても同じ確認が出る。

## 3. 未確認

- なし（スマホの戻すボタンは Android 側の範囲として PO に伝える）。
