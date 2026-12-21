# 実装カード 便1: PC受信箱のヘッダーに「新規リード」入口を追加する

- 設計: `docs/handoff/inbox-new-lead-entry/design.md` §3（Opus 自己審査 APPROVE: 同 §9）
- ブランチ: `release/inbox-new-lead-entry-design`（origin/main 688151038 起点・書類の commit が既に載っている）
- 区分: 画面（frontend）だけ。backend・migrations・scripts・.github は触らない
- PO 承認: 2026-12-22「1」（入口の設計から作る）＋「PRマージ、デプロイまで完走させてくれ」

## 0. 読んだ節と照合（Opus）

- guards/00-common.md: 1手順1コマンド・出力に上限・sleep で待たない・gh run view を使わない → §4 に反映。
- guards/03-file.md: 新しいファイルは丸ごと書く・既存ファイルは1か所ずつ → §2 (1)(5) は新規、(2)(3)(4) は Edit。
- guards/04-worktree.md: 作業場所は new-worktree.sh で作る・push は `git push -u origin HEAD` → 依頼文と §5 に反映。

## 0-1. 守ること

- 1手順1コマンド。出力は `| head -80` などで上限を付ける。sleep で待たない。
- 既存ファイルは Edit、新しいファイルは Write。
- 作業場所は `bash scripts/new-worktree.sh` で作る（clone のまま commit しない）。
- 着手したら最初の返事の1行目に「受領確認: 便1 受信箱の新規リード入口」と書く。

## 1. 先に確かめる実物（違えば BLOCKED）

| ファイル | 行 | 今の中身 |
|---|---|---|
| `frontend/src/pages/leads/LeadsPage.tsx` | 74 | `type CreateFormState = {` |
| `frontend/src/pages/leads/LeadsPage.tsx` | 164 | `  const handleCreateSubmit = async (e: FormEvent) => {` |
| `frontend/src/pages/leads/LeadsPage.tsx` | 292 | `          <Button variant="primary" size="sm" layoutClassName="field-h-md" onClick={() => { setShowCreate(true); setCreateForm(emptyCreateForm); }}>{t("leads.newLead")}</Button>` |
| `frontend/src/pages/leads/LeadsPage.tsx` | 298 | `      {/* 新規作成 Modal（全項目）*/}` |
| `frontend/src/pages/leads/LeadsPage.tsx` | 422 | `      </Modal>` |
| `frontend/src/pages/inbox/InboxPage.tsx` | 84 | `  const showHeaderActions = !isMobile;` |
| `frontend/src/pages/inbox/InboxPage.tsx` | 87 | `    <div className="page-header-actions">` |

- `frontend/src/pages/leads/LeadCreateModal.tsx` がまだ無いこと。
- `frontend/src/locales/ja.json` の `inbox` に `newLead` がまだ無いこと。

## 2. 触るファイル（これ以外は触らない）

### (1) 新規 `frontend/src/pages/leads/LeadCreateModal.tsx`

- `LeadsPage.tsx:74-97`（`CreateFormState`・`emptyCreateForm`）、`:164-192`（`handleCreateSubmit`）、`:298-422`（作成の `<Modal>`）を移す。**項目・順番・選択肢・eslint-disable の注記・送る値は1文字も変えない。**
- 違いは次の4点だけ:
  1. `export function LeadCreateModal({ open, onClose }: { open: boolean; onClose: () => void })`。
  2. 部品の中に `const [createForm, setCreateForm] = useState<CreateFormState>(emptyCreateForm);` と `const [error, setError] = useState("");`、`const invalidate = useInvalidateApi();`、`translateLeadStatus`（`LeadsPage.tsx:144-145` と同じ）を持つ。
  3. 閉じる処理を1つにする: `const handleClose = () => { setCreateForm(emptyCreateForm); setError(""); onClose(); };`。`<Modal onClose>` と「キャンセル」ボタンは `handleClose`。保存成功時は `await invalidate(["leads"]);` のあと `handleClose();`（useEffect で入力を戻さない）。
  4. 失敗の文は `<form>` の最初の子として `{error && <div className="error-message">{error}</div>}`。
- import は使うものだけ（`Modal`・`ChannelTypeCombobox`・`Select`・`Button`・`CountryCombobox`・`MANUAL_LEAD_STATUS_CODES`・`TextareaControl`・`TextFieldControl`・`api`・`useInvalidateApi`・`useTranslation`・`useState`・`FormEvent`）。
- ファイル先頭に注記: `/** リードの新規作成画面。リード画面と受信箱の両方から開く1つの部品（docs/handoff/inbox-new-lead-entry/design.md）。 */`

### (2) 変更 `frontend/src/pages/leads/LeadsPage.tsx`

- `:74-97`・`:164-192`・`:298-422` を消す。`createForm` の state（`:129`）を消す。
- `:292` を `onClick={() => setShowCreate(true)}` にする（ボタンの他の属性は変えない）。
- 消した Modal の場所に `<LeadCreateModal open={showCreate} onClose={() => setShowCreate(false)} />`。
- 使わなくなった import を消す（`ChannelTypeCombobox`・`CountryCombobox`・`TextareaControl`・`MANUAL_LEAD_STATUS_CODES`）。`TextFieldControl` は案件化の画面で使うので残す。

### (3) 変更 `frontend/src/pages/inbox/InboxPage.tsx`

- import: `usePermissions`（`../../hooks/usePermissions`）、`LeadCreateModal`（`../leads/LeadCreateModal`）。
- `const { hasPermission } = usePermissions();` と `const [showLeadCreate, setShowLeadCreate] = useState(false);`。
- `:87` の `<div className="page-header-actions">` の直後（テンプレートのボタンの前）に:
```tsx
      {hasPermission("leads.create") && (
        <Button variant="primary" size="md"
          type="button"
          onClick={() => setShowLeadCreate(true)}
          aria-label={t("inbox.newLead")}
          data-tooltip={t("inbox.newLead")}
        >
          {t("inbox.newLead")}
        </Button>
      )}
```
- `</PageLayout>` の直後（`<>` の中）に `<LeadCreateModal open={showLeadCreate} onClose={() => setShowLeadCreate(false)} />`。
- スマホ用の分岐は足さない（`showHeaderActions` が false のとき操作行ごと出ない）。

### (4) 文言 `frontend/src/locales/ja.json`・`en.json`

- `inbox` の中に `"newLead"` を足す。ja `"新規リード"`、en `"New Lead"`。置く位置は両方で同じにする。

### (5) 試験（新規2本）

- `frontend/src/pages/leads/LeadCreateModal.test.tsx`
  - `api.post` を mock。名前欄に入れて「登録」→ `api.post` が `"/leads"` と、`LeadsPage.tsx:169-185` と同じ15項目のキー（空欄は null、`status` は `"lead"`）で呼ばれ、`onClose` が1回呼ばれる。
  - `api.post` が失敗 → 画面の中に失敗の文が出て、`onClose` は呼ばれない。
- `frontend/src/pages/inbox/InboxPage.newLead.test.tsx`
  - `./useInboxState`・子の部品（`InboxConversationList`・`InboxConversationListMobile`・`InboxMessageThread`・`InboxKartePanel`・`InboxSettingsModal`・`InboxProfileModal`）・`useIsMobile`・`usePermissions` を mock して InboxPage を描く。
  - PC・権限あり → `ja.inbox.newLead` のボタンがある。押すと `ja.leads.newLeadTitle` の画面が出る。
  - 権限なし → ボタンが無い。
  - スマホ（`useIsMobile` が true）→ ボタンが無い。
- 試験の題は英語（lint `local/no-japanese-literal`）。既存の `InboxKartePanel.actionBar.test.tsx:21-22` の `usePermissions` の mock の書き方に合わせる。

### 触らない

- `frontend/src/pages/leads/LeadsPage.statusSave.test.tsx` など既存の試験（変えずに通すこと＝K5）。
- `frontend/src/components/`・CSS・backend・migrations・scripts・`.github/`。

## 3. 想定分岐

| 起きたこと | すること |
|---|---|
| §1 の行が違う | 中身が同じで行番号だけ違うなら続ける。中身が違えば BLOCKED: |
| 既存 `LeadsPage.statusSave.test.tsx` が落ちる | NEEDS_DECISION:（文面そのまま）。既存の試験を書き換えて通さない |
| InboxPage の mock が多すぎて描けない（mock しても例外が出る） | NEEDS_DECISION:（例外の文面そのまま）。試験を消して進めない |
| lint・`check:all` が新しいコードで落ちる | 文面どおりに直してよいのは import の並び・未使用 import・型だけ。それ以外は NEEDS_DECISION: |
| 触っていないファイルの理由で検査が落ちる | 落ちた検査名と文面を書いて続ける。直さない |
| `npm ci` が通らない | BLOCKED: |

## 4. 確かめの命令（frontend で上から1つずつ）

1. `npm ci`
2. §2 (1)〜(5) を入れる
3. `npx vitest run src/pages/leads src/pages/inbox/InboxPage.newLead.test.tsx 2>&1 | tail -40`
4. `npm run check:all 2>&1 | tail -40`
5. `npm run build 2>&1 | tail -20`
6. `git status --short` → §2 の7ファイル（LeadCreateModal.tsx・LeadsPage.tsx・InboxPage.tsx・ja.json・en.json・試験2本）だけ（作業場所の登録ファイルは除く）
7. `grep -c 'customer_name' src/pages/leads/LeadsPage.tsx` の値を書く（案件化・一覧の分は残る。作成画面の分が消えたかを Opus が見る）

## 5. 終わり方

- commit を1つ作り（文は `feat: add new-lead entry to PC inbox header (shared LeadCreateModal)`）、`git log --oneline -1` で確かめてから `git push -u origin HEAD:release/inbox-new-lead-entry-design` で push する。
- 停止するときは、止まった命令とその文面をそのまま書き、最後の行を `BLOCKED: 理由` か `NEEDS_DECISION: 理由` にする。
- うまくいったら最後の行を `DONE: <sha>` にする。

END OF CARD
