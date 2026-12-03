# 全停止スイッチの画面（止める・戻す）— 設計

- 状態: 設計案 第5版（Opus 作成。第1版 `ac1def068`・第2版 `ff88d05dc`・第3版 `fa05d30dc` はクラウドの審査で REVISE。第4版 `2359b7089` は APPROVE（小さい指摘 5 件）。§12〜§15 で全部の指摘に答えた。PO の実装承認はまだ）
- 現在地: `docs/handoff/ai-ops-247/halt-switch-ui-recon.md`（以下 recon）
- 関連 ADR: ADR-1012（Decision 3・4: 全停止は保守 API の 1 か所）、ADR-1039 Decision 5（再開は super admin のログインだけ）、ADR-1010（API の形の正本は FastAPI のスキーマ・手書きの型を新しく作らない）、ADR-1054（画面のデータの取り方は写しの置き場 1 つ）、ADR-1016（変わった合図。止める・戻すの口は合図の対象外のまま・§4-6 の 6）、ADR-152、ADR-1071（失敗の文に次にすることを書く）、ADR-144（金型）、ADR-067（デザイントークン）、ADR-027（i18n）
- PO の決定:
  - 2026-12-04「1」: 目標の案（１）〜（５）で進める
  - 2026-12-04「1」: 「誰」は「AIの合言葉」「あなた」「ほかの最高管理者」の 3 通りで出す（名前は出さない・写しを作らない）
  - 2026-12-04「1」: クラウドで設計審査 → 合格なら設計書の PR

## 1. 目的（PO の言葉）

全部を止めるスイッチを、しんごさんが画面で止めて、画面で戻せるようにする。今は戻す手段が最高管理者のログインの API だけで、画面が無い（recon §2・§5）。このため 4b の V4（止める確かめ）を省いた。

## 2. 対象と対象外

- 対象:
  1. 新しい画面 frontend/src/pages/super-admin/OpsHaltPage.tsx（＋試験 OpsHaltPage.test.tsx。どちらも新規）
  2. 全体設定のメニューに組「保守」を 1 つ足し、項目「AI保守の止めスイッチ」を 1 行
  3. 道筋 1 行・見出し 1 行・ja/en の文言
  4. backend の返り値の型を 1 つ足す（`response_model`。返す中身は変えない。§4-0）と、その試験・`frontend/api-contract/openapi.json` の作り直し
- 対象外:
  - DB・nginx・migration（変更 0。口は既にある・recon §2・§3）
  - 口の権限・返す中身・SQL の変更
  - 止まっていることを知らせる鳴らす条件（recon §4 で無いと分かった。別テーマの候補として §9 に書く）
  - agent-console 側の全停止の読み取り（recon §4。別テーマ）
  - 人の名前の表示（PO「1」で対象外）

## 3. 変更前と変更後

| | 変更前 | 変更後 |
|---|---|---|
| 状態を見る | 合言葉で API を読む台本だけ | 全体設定 → 保守 → AI保守の止めスイッチ で 4 項目が見える |
| 止める | 台本か AI の合言葉 | 画面のボタン（理由 1 行が必須） |
| 戻す | 最高管理者のログインの API だけ（画面なし・本番で未使用） | 画面のボタン（理由 1 行が必須） |
| 状態の正本 | `public.ops_control` id=1 | 同じ（画面は読んで出すだけ。画面の写しは ADR-1054 の置き場 1 つだけ） |
| 返り値の型 | 3 つの口とも 200 の型が空（`frontend/api-contract/openapi.json` の schema が `{}`） | `OpsControlState` の 1 つ。画面は生成された型を使う |

## 4. 作り（実装役が迷わない粒度）

### 4-0. backend の返り値の型（ADR-1010 Decision 1・3）

ADR-1010 は Accepted で「手書きの型を新しく作らない」「型の無い口には置き換えの便で `response_model` を付ける」と決めている。3 つの口は 200 の型が空なので、画面で使う前に型を付ける（CLAUDE.md「ADR と実装が食い違う所は ADR を優先」）。

1. `backend/app/routers/ops.py:707` の `OpsControlChange` の直後に足す:

   ```python
   class OpsControlState(BaseModel):
       halt_all: bool
       changed_at: datetime | None
       changed_by: str | None
       reason: str | None
   ```

   - `datetime` は既に import 済み（`backend/app/routers/ops.py:14`）。`BaseModel` も同じ（`backend/app/routers/ops.py:20`）。
   - null を許す理由: 行が無いとき `halt_all=False`・他は null を返す（`backend/app/routers/ops.py:763`）。`reason` は表でも null 可（`migrations/20261016_100000_create_ops_incident_tables.sql:70`）。
2. 3 つの口の飾りに `response_model=OpsControlState` を足す。変えるのはこの引数だけ:
   - `backend/app/routers/ops.py:747` `@router.get("/ops/control", response_model=OpsControlState, dependencies=[Depends(require_ops_reader)])`
   - `backend/app/routers/ops.py:767` `@router.post("/ops/control/halt", response_model=OpsControlState)`
   - `backend/app/routers/ops.py:776` `@router.post("/ops/control/resume", response_model=OpsControlState)`
   - 関数の中身・SQL・権限は変えない。
3. 試験 `backend/tests/test_ops_router.py` に 1 件足す。GET・halt・resume の返り値のキーがちょうど `{"halt_all","changed_at","changed_by","reason"}` の 4 つで、行が無いときの GET が `{"halt_all": False, 他は None}` であること。行を消すのは既存の試験と同じく `ops_control_lock` の中で `_clear_control` を使う（`backend/tests/test_ops_router.py:144-150`・`:363`）。既存の試験（`:355-395`）はそのまま通ること。
4. `cd backend && ENVIRONMENT=test python -m tools.export_openapi ../frontend/api-contract/openapi.json` で作り直してコミットする（CI `.github/workflows/api-contract-check.yml:38・53-56` が差を赤にする）。差は ops/control の 3 つの口の 200 と `OpsControlState` の追加だけであること。
5. ほかの読み手への影響: 返り値を読むのは起こす係（`scripts/ops/ai_wake.py:137-138`）と応急処置係（`scripts/ops/first_aid.py:140-141`）で、どちらも `halt_all` だけを読む。`git grep -n changed_at origin/main -- scripts backend/app frontend/src` の該当のうち、この表の `changed_at` を読むのは `backend/app/routers/ops.py` の SQL だけ（ほかの該当は `password_changed_at` など別の列）。時刻の文字の細部（末尾が `+00:00` か `Z` か）が変わっても読み手に影響しない。守衛の口は DB を直接読む（`backend/app/routers/ops_guard.py:195-196`）ので影響しない。

### 4-1. 配線（SSOT・ADR-1054）

- 型: `import type { components } from "../../api/generated/schema"`。状態は `components["schemas"]["OpsControlState"]`、送る本文は `components["schemas"]["OpsControlChange"]`（既存の使い方の例: `frontend/src/pages/inventory/OwnInventoryPage.tsx:11`）。手書きの interface は作らない。
- 読む: `const control = useApiQuery<OpsControlState>("/ops/control")`（`frontend/src/lib/query/apiQuery.ts:52-74`。中で `api.get` を呼び、`frontend/src/lib/api.ts:32` の前置き `/api/v1` が付く）。画面に出すのは `control.data` の 4 項目だけ。`useState` に写さない。
- 止める: `api.post<OpsControlState>("/ops/control/halt", { reason })`。戻す: `api.post<OpsControlState>("/ops/control/resume", { reason })`（`backend/app/routers/ops.py:767-782`）。
- 送った後: 成功したら `const invalidateApi = useInvalidateApi()`（`frontend/src/lib/query/apiQuery.ts:105-112`）で `await invalidateApi(["ops", "control"])` を呼び、写しを取り直す。返り値で画面を直接書き換えない（取り方を 1 つにする。ADR-1054 の「書き込みが成功したら同じ取り直しを画面が自分で呼ぶ」・手本 `frontend/src/pages/super-admin/ViewerAccountsPage.tsx:204-205・243`）。
- 読み直し（§4-6）: `const res = await control.refetch()`。写しの置き場は `staleTime` を持たない（`frontend/src/lib/query/apiQuery.ts:23-31`）ので、必ず API を読む。取り直した値は写しに入り、画面も同じ値になる。
- 画面の中で新しい値を作らない。保存は API だけ。localStorage 等に写さない。
- 状態の名前: `set〇〇Loading(true)` の形の行は作らない（`frontend/scripts/check-loading-clear.js:29` が新しいファイルの 1 行でも赤にする）。読み込み中は `control.isLoading`、読み直し中は `isRechecking`、送っている間は `isSubmitting` という名前の `useState` にする。
- 押した向き: `const [pendingAction, setPendingAction] = useState<"halt" | "resume" | null>(null)`。これはサーバーの値の写しではなく、押した人の意図だけを持つ（K5b の「状態を写す行」に当たらない）。決め方は §4-6。
- 理由の入力: `const [reason, setReason] = useState("")`。小窓を開く時（`setPendingAction` で halt か resume を入れる時）に必ず `setReason("")` で空にする。前に書いた理由を逆向きの小窓に残さない。
- 小窓の中の失敗の文: `const [submitError, setSubmitError] = useState<string | null>(null)`。小窓を開く時と閉じる時に null に戻す（§4-6 の 4c）。
- 取り直し中（`control.isFetching` が true で `control.isLoading` が false の間・タブに戻った時や送った後）: 中身を消さず、見出しの横に金型 `Spinner size="sm"`（`frontend/src/components/loading/Spinner.tsx:5・27`）を出す（ADR-1054:21）。新しい CSS は作らない。

### 4-2. 「誰」の出し方（PO「1」）

`changed_by`（`backend/app/routers/ops.py:721-724`）と、ログイン中の人の `useAuth().user.uid`（`frontend/src/contexts/AuthContext.tsx:25-26・50・136`。`uid` は札の `sub`＝`str(users.id)`・`backend/app/auth/self_tokens.py:90`）を比べるだけ。

| `changed_by` | 出す文言のキー |
|---|---|
| `"ops_token"` | `superAdmin.opsHalt.byOpsToken`（AIの合言葉） |
| `"super_admin:" + user.uid` と一致 | `superAdmin.opsHalt.byYou`（あなた） |
| `"super_admin:"` で始まりそれ以外 | `superAdmin.opsHalt.byOtherSuperAdmin`（ほかの最高管理者） |
| `null`（一度も切り替えていない） | 値を渡さない → 金型が「未登録」を出す（`frontend/src/components/ReadOnlyField.tsx:22-25`） |
| 上のどれでもない文字 | `superAdmin.opsHalt.byUnknown`（不明） |

### 4-3. 画面の部品（金型だけ。新しい CSS ファイルは作らない）

| 場所 | 金型 | 根拠 |
|---|---|---|
| 全体 | `SectionCard`（title=`superAdmin.opsHalt.title`） | `frontend/src/components/SectionCard.tsx:15-24` |
| 縦の並び | `Stack`（gap はトークン段階） | `frontend/src/components/Stack.tsx:4-5・25` |
| 今の状態 | `ReadOnlyField`（label=`fieldState`）の value に `Badge`。動いている=`variant="success"`（`badgeRunning`）・止めている=`variant="danger"`（`badgeHalted`） | `frontend/src/components/ReadOnlyField.tsx:14-20`、`frontend/src/components/Badge.tsx:16` |
| いつ・誰が・なぜ | `ReadOnlyField` 3 つ（label=`fieldChangedAt`・`fieldChangedBy`・`fieldReason`）。いつ は既存の `formatDate(iso, i18n.language)`（日本時間・分まで・`frontend/src/features/tcg-analysis-review/formatDateTime.ts:2-12`。super-admin の `frontend/src/pages/super-admin/MetaReviewPage.tsx` が既に同じものを使う） | 同上 |
| 止まる物の説明 | `Callout variant="info"`。title=`calloutTitle`、本文=`calloutBody` | `frontend/src/components/Callout.tsx:13・19・25`、recon §4 |
| ボタン | 動いている時は `Button variant="danger"`（`buttonHalt`）、止めている時は `Button variant="primary"`（`buttonResume`）。1 画面に 1 個だけ出す。`control.data` が無い間（最初の読み込み中・失敗した時）はボタンを出さない（`halt_all` が無いのに halt と決めないため）。`isRechecking` の間は `loading`（`frontend/src/components/Button.tsx:31`）で押せない。`control.isFetching` の間も押せない | `frontend/src/components/Button.tsx:7・13・31` |
| 確かめの小窓 | `ConfirmModal`（open=`pendingAction !== null`）。title・確定の文字・送り先の口・`danger` は `pendingAction` の値だけで決める（`control.data.halt_all` から決めない・§4-6）。title=`confirmHaltTitle` か `confirmResumeTitle`、確定の文字=`buttonHalt` か `buttonResume`。message の中に、読み直した今の記録（いつ・誰が・なぜ を `ReadOnlyField` で）と `overwriteNote` と `Textarea`（label=`reasonLabel`・`maxLength={500}`）。理由が空白だけの間は `confirmDisabled`。`isSubmitting` の間は `confirmLoading`。止める時だけ `danger`。送る失敗の文（`submitError`）は message の中の一番上に `Callout variant="warning"` で出す（画面の Callout は小窓の後ろに隠れるため）。`isSubmitting` の間は `onCancel` で何もしない（Esc・×・背景で閉じない・`frontend/src/components/Modal.tsx:70-78`） | `frontend/src/components/ConfirmModal.tsx:6-19`、`frontend/src/components/Textarea.tsx:28-29`、`backend/app/routers/ops.py:707`（1〜500 字） |
| 読み込み中 | `control.isLoading` の間は `LoadingBlock`。取り直し中は §4-1 の小さな `Spinner` | `docs/CC_UI_GOVERNANCE.md:27`、ADR-1054:21 |
| 失敗・状態の変化 | `Callout variant="warning"`。title=`noticeTitle`、本文は §4-7 の表の文 | `frontend/src/components/Callout.tsx:13・19` |

- 画面の外側は `PageLayout navKey="nav.superAdminOpsHalt"` で包む。403 の表示も同じ `PageLayout` で包む（手本 `frontend/src/pages/super-admin/TaxRatesPage.tsx:124-131`）。
- 色・余白の直値、生の `<textarea>`・`<button>`、`ui-allow` は 0 件にする。
- 文言のキーは §4-7 の表がすべて（ここに出た名前は `superAdmin.opsHalt.` の後ろ）。表に無い文言を足さない。

### 4-4. 足す場所（1 行ずつ）

1. `frontend/src/pages/super-admin/settings/settingsNav.ts`: `SETTINGS_OPS_ITEMS = [{ key: "ops-halt", labelKey: "nav.superAdminOpsHalt" }]` を足す。
2. `frontend/src/pages/super-admin/settings/SettingsHubPage.tsx:36-53`: `groups` に組 `superAdmin.settings.groupOps`（保守）を足し、`allKeys` に `SETTINGS_OPS_ITEMS` を含める。
3. `frontend/src/App.tsx:327-343` の `/super-admin/settings` の子に `<Route path="ops-halt" element={<OpsHaltPage />} />`。
4. `frontend/src/config/routeTitles.ts`: `"/super-admin/settings/ops-halt": "nav.superAdminOpsHalt"`。
5. `frontend/src/locales/ja.json`・`frontend/src/locales/en.json`: §4-7 の表のキーを同じ名前で足す（ADR-027）。文は表のとおり。
6. 画面の中でも `useSuperAdmin()` で 403 の表示（`frontend/src/pages/super-admin/TaxRatesPage.tsx` と同じ二重の守り）。判定中（`loading`）の間は `LoadingBlock` を出し、「権限がありません」を出さない（手本 `frontend/src/pages/super-admin/TaxRatesPage.tsx:120-122`）。最高管理者でない間は `useApiQuery` の `enabled` を false にして読みに行かない。
7. `frontend/src/pages/super-admin/settings/SettingsHubPage.test.tsx` の組と項目の数の確かめ（`:41-53`）に、組「保守」と 1 項目を足す。

### 4-5. 触らない範囲

`backend/` のうち §4-0 の 3 か所（型 1 つ・飾りの引数 3 つ・試験 1 件）以外の全部・`migrations/`・`nginx/`・`scripts/ops/`・`monitoring/`・ほかの設定項目・金型の中身（`frontend/src/components/*`）・写しの置き場（`frontend/src/lib/query/apiQuery.ts`）・例外の表（`frontend/scripts/error-text-next-action-baseline.json`・`frontend/scripts/loading-clear-baseline.json`）。

### 4-6. 古い画面のまま押したときの守り

`ops_control` は id=1 の 1 行の上書きで、前の `changed_by`・`reason` は消える（履歴はサーバーのログ `backend/app/routers/ops.py:743` だけ）。古い画面で押すと、ほかの人の記録を知らずに消してしまう。

0. ボタンを押した瞬間に向きを決める。押した時の `control.data.halt_all` が false なら `"halt"`、true なら `"resume"`。この値を手元の変数に持ち、下の 3 で一致したら `setPendingAction(その値)` で小窓を開く。小窓の見出し・送り先の口・`danger` は以後この値だけで決める。
1. ボタンを押すと、小窓を開く前に `control.refetch()` で 1 回読み直す（`isRechecking` の間はボタンを押せない）。
2. 読み直しが失敗（`res.isError`）: 小窓を開かずに `errorLoad` を出す。何も送らない。
3. 読み直した `res.data.halt_all` が、押したボタンの前提（押した時の `control.data.halt_all`）と違うとき: 小窓を開かずに `stateChanged` を出す。画面は写しが新しい値になっているので、そのまま新しい状態を出す。何も送らない。
4. 同じとき: 小窓に読み直した今の記録（いつ・誰が・なぜ）を出し、`overwriteNote` を添える。
4b. 小窓を開いている間（`isSubmitting` でない間）に写しが取り直され（タブに戻った時など・`frontend/src/lib/query/apiQuery.ts:5`・ADR-1054:18）、`control.data.halt_all` が `pendingAction` の前提（halt なら false・resume なら true）と違ったら、小窓を閉じ（`setPendingAction(null)`）、`stateChanged` を出す。何も送らない。
4c. 送って成功したら、先に `setPendingAction(null)` で小窓を閉じてから取り直す（4b が自分の送った結果で動かないように）。失敗したら小窓は開いたままで、§4-7 の文を `submitError` に入れて小窓の中に出す（§4-3）。
5. 読み直しと送る間の数秒に、ほかの人が切り替える場合は残る。API は上書きで、同じ向きに何度送っても結果は同じ（`backend/app/routers/ops.py:710-718`）。逆向きに切り替わっていた場合も、送った後の取り直しで画面が正しい状態になる。
6. 止める・戻すの口は「変わった合図」の対象外のまま（`backend/app/realtime/topics.py:171-172`・ADR-1016）。合図は足さない。ほかの最高管理者の画面は、タブに戻った時の取り直し（ADR-1054:18）と、押した時の 1 の読み直しで追いつく。

### 4-7. 文言（すべてのキー）

`check:error-text-next-action`（`frontend/package.json:48` の `check:all` に入る。`frontend/scripts/check-error-text-next-action.js:28-29`）は、ja の文が /失敗|エラー|できません/ に当たるのに /もう一度|お試し|連絡|確認して|ください/ が無いと赤にする。下の文はすべて通る（失敗の言葉を含む文は次にすることも含む。それ以外の文は失敗の言葉を含まない）。例外の表は触らない。

| キー | いつ・どこ | ja | en |
|---|---|---|---|
| `nav.superAdminOpsHalt` | メニューと見出し | AI保守の止めスイッチ | AI maintenance stop switch |
| `superAdmin.settings.groupOps` | メニューの組 | 保守 | Maintenance |
| `superAdmin.opsHalt.title` | SectionCard の見出し | AI保守の止めスイッチ | AI maintenance stop switch |
| `superAdmin.opsHalt.fieldState` | 今の状態の名前 | 今の状態 | Current state |
| `superAdmin.opsHalt.badgeRunning` | 動いている | 動いている | Running |
| `superAdmin.opsHalt.badgeHalted` | 止めている | 止めている | Stopped |
| `superAdmin.opsHalt.fieldChangedAt` | いつ | 切り替えた時刻 | Changed at |
| `superAdmin.opsHalt.fieldChangedBy` | 誰 | 切り替えた人 | Changed by |
| `superAdmin.opsHalt.fieldReason` | なぜ | 理由 | Reason |
| `superAdmin.opsHalt.byOpsToken` | §4-2 | AIの合言葉 | AI ops key |
| `superAdmin.opsHalt.byYou` | §4-2 | あなた | You |
| `superAdmin.opsHalt.byOtherSuperAdmin` | §4-2 | ほかの最高管理者 | Another super admin |
| `superAdmin.opsHalt.byUnknown` | §4-2 | 不明 | Unknown |
| `superAdmin.opsHalt.calloutTitle` | 説明の見出し | 止めると止まるもの | What stops |
| `superAdmin.opsHalt.calloutBody` | 説明の本文 | 止めている間は、AIを起こす係・応急処置の係・守衛の受け口が動きません。戻せるのは最高管理者だけです。 | While stopped, the AI wake job, the first-aid job and the guard endpoint do not run. Only a super admin can resume. |
| `superAdmin.opsHalt.buttonHalt` | 止めるボタン | 止める | Stop |
| `superAdmin.opsHalt.buttonResume` | 戻すボタン | 戻す | Resume |
| `superAdmin.opsHalt.confirmHaltTitle` | 止める小窓の見出し | AI保守を止めますか | Stop AI maintenance? |
| `superAdmin.opsHalt.confirmResumeTitle` | 戻す小窓の見出し | AI保守を戻しますか | Resume AI maintenance? |
| `superAdmin.opsHalt.reasonLabel` | 理由の欄 | 理由（1〜500字） | Reason (1 to 500 characters) |
| `superAdmin.opsHalt.overwriteNote` | §4-6 の 4 | この記録は上書きされます。 | This record will be overwritten. |
| `superAdmin.opsHalt.noticeTitle` | 知らせの枠の見出し | お知らせ | Notice |
| `superAdmin.opsHalt.errorLoad` | 開いたときの読み込み・小窓の前の読み直しが失敗 | 今の状態の読み込みに失敗しました。ページを再読み込みして、もう一度お試しください。 | Could not load the current state. Reload the page and try again. |
| `superAdmin.opsHalt.errorForbidden` | 送って 403 | 最高管理者のログインでないため、切り替えできません。最高管理者でログインし直してください。 | You cannot switch this because you are not signed in as a super admin. Sign in again as a super admin. |
| `superAdmin.opsHalt.errorInput` | 送って 422 | 理由を送れませんでした。理由を1〜500字で入れて、もう一度お試しください。 | The reason was not accepted. Enter 1 to 500 characters and try again. |
| `superAdmin.opsHalt.errorGeneric` | それ以外の失敗 | 切り替えに失敗しました。少し待って、もう一度お試しください。続くときは担当エンジニアに連絡してください。 | Could not switch. Wait a moment and try again. If it keeps failing, contact the engineer in charge. |
| `superAdmin.opsHalt.stateChanged` | §4-6 の 3 | 画面を開いている間に状態が変わりました。最新の状態を確認してから、もう一度押してください。 | The state changed while this page was open. Check the latest state, then press the button again. |

- 「権限がありません」は既存のキー `superAdmin.accessDenied`（`frontend/src/pages/super-admin/TaxRatesPage.tsx:128`・`frontend/src/pages/super-admin/settings/SettingsHubPage.tsx:30`）を `Callout variant="warning"`（title にこのキー）で出し、新しいキーは作らない。

## 5. 代わりの案と選んだ理由

| 案 | 採らない理由 |
|---|---|
| 新しいトップのメニュー「保守」を作る | 最高管理者の入口が増える。全体設定（左メニューの組）に 1 組足す方が既存の形（ADR-149・hub-shell）に沿う |
| 「誰」に名前を出す | PO「1」で対象外。backend の変更と試験が増える |
| 戻すだけの画面 | PO「1」（目標の案）で止める・戻すの両方 |
| 返り値の型を画面で手書きする（backend を変えない） | ADR-1010 Decision 1（手書きの型を新しく作らない・Accepted）とぶつかる。backend の差は型 1 つと引数 3 つで小さい |
| `useState`＋`api.get` で読む（消費税率の画面と同じ形） | ADR-1054（Accepted）の取り方とぶつかる。写しの置き場が 2 つになる |
| 送った返り値で写しを直接書き換える | 取り方が 2 通りになる。取り直し 1 回の差は小さい |
| 送るときに「前の状態」を API に渡し、違えば 409 で断る | 断る口を作るには backend の SQL と試験の変更が要り、今回の目的より大きい。§4-6 の読み直しで、古い画面で押す場面の大半を防げる |

## 6. 危険と対処

| 危険 | 対処 |
|---|---|
| 間違って止める（止めている間は応急処置係も止まる・recon §4） | 確かめの小窓＋理由が必須。止めている間は Badge「止めている」。止まる物を Callout で先に書く |
| 止めたことに誰も気づかない（鳴らす条件が無い・recon §4） | 今回は画面で見える所まで。知らせは §9 の別テーマ |
| 最高管理者でない人が開く | 全体設定の入口で拒否（`frontend/src/pages/super-admin/settings/SettingsHubPage.tsx:26-34`）＋画面でも拒否＋API でも 403（読む・止める口は `backend/app/routers/ops.py:115-130`、戻す口は `:133-147`・試験 `backend/tests/test_ops_router.py:355-395`） |
| 古い画面のまま押して、ほかの人の記録を上書きする | §4-6 の読み直し。読み直しと送る間の数秒は残る（§4-6 の 5） |
| 型を付けた後、返り値が型に合わず 500 になる | 型は表の列と同じ（`migrations/20261016_100000_create_ops_incident_tables.sql:65-72`）で、行が無い時の null も許す。§4-0 の 3 の試験で、行が有る時と無い時の両方を確かめる |
| 新しい画面が CI の機械点検で赤になる | `set〇〇Loading` の形を使わない（§4-1）。文言は §4-7 の表だけ |

## 7. 受入条件

| 基準 | 検証方法 |
|---|---|
| K0 試験の作り（K1〜K4c 共通） | `useAuth` を uid 付きの偽物に、`useSuperAdmin` を true/false を返す偽物に `vi.mock` で差し替える（手本 `frontend/src/components/AccountCompanySaveButtonMigration.test.tsx:14-16`・`frontend/src/pages/super-admin/settings/SettingsHubPage.test.tsx:10`）。`useApiQuery` は uid が無いと読みに行かず（`frontend/src/lib/query/apiQuery.ts:56・69`）、本物の `useSuperAdmin` は `/me/permissions` を読む（`frontend/src/hooks/useSuperAdmin.ts:20`）ため。`api.get` の回数は第1引数が `/ops/control` の呼び出しだけを数える |
| K1 最高管理者には全体設定の左メニューに組「保守」と項目「AI保守の止めスイッチ」が出る。最高管理者でなければ画面は「権限がありません」で、`/ops/control` を読みに行かない | vitest（`useSuperAdmin` を true/false にして描画・`frontend/src/pages/super-admin/settings/SettingsHubPage.test.tsx` の組と項目の数・false の時 `api.get` が 0 回）＋本番で PO の目視 |
| K2 4 項目（状態・いつ・誰・なぜ）が出る。誰は §4-2 の 5 通りすべてで期待の文言 | vitest（`api.get` の返り値の `changed_by` を 5 通り与える） |
| K3 理由が空なら確定を押せない。入れて押すと止める/戻すの口に `{reason}` を 1 回だけ送り、その後 `/ops/control` を取り直して画面の Badge が切り替わる | vitest（`api` を vi.mock し、`api.get` は 1 回目=前の状態・2 回目=読み直し・3 回目=切り替え後を返す。`api.post` の呼ばれ方と回数・`/ops/control` への `api.get` が 3 回・画面の Badge）。各試験の後に `queryClient.clear()`（手本 `frontend/src/components/AccountCompanySaveButtonMigration.test.tsx:10・33`） |
| K4 失敗のとき（403・422・500・読み直しの失敗）に §4-7 の文言が出て、状態は変わらない。送る失敗の文は小窓の中に出て、小窓は開いたまま | vitest（`api.post` / `api.get` を失敗させる。送る失敗では文が `role="dialog"` の中にあること） |
| K4b 小窓を開く前の読み直しで `halt_all` が違えば、`api.post` は 0 回で、画面が読み直した状態になり `stateChanged` が出る | vitest（`/ops/control` への `api.get` の 2 回目に逆の値を返す） |
| K4c 「止める」で小窓を開いた後、写しが取り直されて `halt_all` が true（ほかの人が止めた）になると、小窓が閉じて `stateChanged` が出る。`api.post` は 0 回（戻すの口にも止めるの口にも送らない） | vitest（小窓を開いた後に `invalidateApi(["ops","control"])` 相当で取り直させ、3 回目の `api.get` に `halt_all: true` を返す。`api.post` が 0 回・小窓の見出しが消える・`stateChanged` が出る） |
| K5 金型以外の部品・色/px の直値・`ui-allow` が 0 件。ja/en のキーが同じ。`check:error-text-next-action`・`check:loading-clear` が緑で、例外の表に変更 0 | CI（`check:all`・UI ガバナンス検査・i18n 検査）＋ PR の差分の grep |
| K5b 3 つの口の 200 の型が `OpsControlState`。画面に手書きの interface が 0 件。画面に `useState` で状態を写す行と `api.get(` の直書きが 0 件 | CI（`.github/workflows/api-contract-check.yml`）＋ §4-0 の 3 の pytest ＋ PR の差分の grep（`interface OpsControl`・`api.get(` が OpsHaltPage.tsx に 0 件） |
| K6 本番で PO が画面から止めると、止めた後の最初の起こす係の回の記録が `result=halted` になる（PO 承認の目標（４）「1 分以内」の値） | PO の `!` 台本が `GET /ops/control` の `changed_at` の生の値（秒まで）と、`/tmp/ai-wake.log` の行の時刻を読む。行の時刻は回の始まりで、秒は切り捨て（`scripts/ops/ai_wake.py:340`）。判定:「`changed_at` より後に始まった最初の回の行が `result=halted`」かつ「その行の時刻 − `changed_at` ≦ 60 秒」（PO 承認の値のまま）。61 秒以上のときは自分で○にせず、回の始まりの遅れの秒を添えて PO に返す。画面の時刻（分まで）は使わない。指標 `salesanchor_ai_wake_halted` が 1 になるのを Opus が Grafana（読むだけ）で読む（`scripts/ops/ai_wake.py:196-204`） |
| K7 戻すと、戻した後の最初の回の記録が `result=halted` 以外になり、指標が 0 に戻る | K6 と同じ台本。判定:「戻した `changed_at` より後に始まった最初の回の行が、`result=` を含み `result=halted` ではない」かつ「行の時刻 − `changed_at` ≦ 60 秒」（61 秒以上は K6 と同じく PO に返す）。`ai_wake failed:` の行（`scripts/ops/ai_wake.py:353・361`。台本の記録には標準エラーも入る）は `result=` を含まないので○に数えない。戻した `changed_at` より後の最初の回が `ai_wake failed:` の行だったら、K7 は×として PO に返す（次の回を待って○にしない。その道では記録の書き込み `write_run` が呼ばれず指標も 1 のまま残る・`scripts/ops/ai_wake.py:344・357`）。返すときは failed の行の数と中身の1行目を添える |
| K8 K6・K7 の間に、ほかの指標の悪化（AIWake・FirstAid の鳴らす条件）が 0 件 | Grafana の `ALERTS` |
| K9（参考） 止めている間、起こした行（wake）の件数が増えない | 台本で止める前と戻す直前に `/ops/events?kind=ai&round_step=wake` の件数を数える（4b の台本3と同じ読み方・Mac の ~/CC報告ファイル-keep/ai-wake-4b/script3.sh の 100〜102 行目）。あわせて起こす候補があったかを記録する。候補が 0 件なら K9 は「止めなくても増えない」ので、V4 の判定には使わない |

V4（`docs/handoff/ai-ops-247/card-stage4-bin4.md:213`「全停止を入れた 2 分間、wake が増えない。外した後に動き出す」）の判定:

- 前半「2 分間 wake が増えない」: 止めている間の記録が、続けて 2 行以上すべて `result=halted` であること（2 分以上）。起こす係は全停止を見ると、起こす候補を探す前に終わる（`scripts/ops/ai_wake.py:343-346` で返る。候補を探すのは `:348-349`）。なので `result=halted` の行は「その回は wake を作っていない」ことを示す。K9 は候補が有った時だけ補強に使う。
- 後半「外した後に動き出す」: K7。
- 前半と後半と K6・K8 が○なら、V4 も済んだと扱う。

## 8. 計画（便）

- 便1（1 PR）: §4 をすべて（backend の型 1 つ＋試験 1 件＋`frontend/api-contract/openapi.json`＋frontend）。危険パス（`migrations/`・`.github/workflows/deploy.yml`・本番 `scripts/`）を含まないので ADR-136 の GO 記録の対象外。main に入ると本番に反映される。
- 本番での確かめ: 反映後、PO が画面で「止める」→ 2〜3 分待つ（その間、応急処置係も止まる）→ PO が「戻す」→ PO が `!` で K6・K7・K9 の台本を流す → Opus が K6〜K9 と指標を読む。

## 9. 継続（維持の仕組み）と別テーマ

- 守り手: 試験 OpsHaltPage.test.tsx（K1〜K4c）・pytest（§4-0 の 3）・CI の `api-contract-check`・UI ガバナンス／i18n・`check:error-text-next-action`・`check:loading-clear`（K5・K5b）。backend の権限は既存の `backend/tests/test_ops_router.py:355-395`。
- 別テーマの候補（今回は作らない・PO 判断）:
  - 止めたままを知らせる鳴らす条件（例: `salesanchor_ai_wake_halted == 1` が 30 分続く）
  - agent-console の誤り報告の側も全停止を見る（ADR-1039:29 と実物の差・recon §4）
  - 切り替えの履歴を表に残す（今はサーバーのログだけ・§4-6）

## 10. 外部・過去事例の参照と我々への応用

不要。理由: 既存の API に画面と返り値の型を付けるだけで、仕組みの選び方の判断が無い。全停止スイッチそのものの根拠は `docs/handoff/ai-ops-247/design.md:159`（AWS 2025-10）で既に記録済み。画面のデータの取り方は社内の決まり（ADR-1054）と手本の画面（`frontend/src/pages/super-admin/ViewerAccountsPage.tsx`）に合わせる。

## 11. 自己審査（Architect・同じ AI による審査。独立の第二者審査ではない）

- 判定: APPROVE（設計合格）。クラウドの再審査を受ける。
- 根拠:
  - 口・権限・返り値・試験・通り道を実物の行で確かめた（recon §2・§3）。backend の変更は型と引数だけで、返す中身・権限・SQL は変えない（§4-0）。
  - データの写しを作らない（§4-1・§4-2）。画面の状態は ADR-1054 の写しの置き場 1 つだけ。型は生成物だけ。
  - 使う部品はすべて既存の金型で、ファイルの行を示した（§4-3）。文言はキーを全部書いた（§4-7）。新しい CSS・新しい金型は 0。
  - 受入条件はすべて試験か観測値で○×が付く（§7）。時刻は秒まである元どうしで比べ、「`changed_at` より後の最初の回」で判定する。
- 未解決: なし。
  - first_aid の cron が毎分かは、カード（`docs/handoff/ai-ops-247/card-stage3-bin-g.md:1119`）の記載で、本番の crontab は今回見ていない。K6〜K9 の判定は起こす係の記録・指標と wake の件数だけで決まるので、設計の合否には効かない。

## 12. 第1版の審査（クラウド・2026-12-04・REVISE）への答え

| 指摘 | 重さ | 直したところ |
|---|---|---|
| 返り値の型が無く、画面で手書きすると ADR-1010 とぶつかる | 直さないと実装できない | 案 (b) を採った。backend に `response_model` を足す（§4-0）。画面は生成型だけ（§4-1・K5b） |
| 失敗の文が `check:error-text-next-action` に掛かる | 直さないと実装できない | ja/en の文を全部書いた（§4-7・K5） |
| K9 は起こす候補が無いと止めなくても○になる | 直したほうがよい | K9 を参考に下げ、V4 は `result=halted` の行と K7 で判定（§7） |
| 画面の時刻は分までで 1 分以内を測れない | 直したほうがよい | `changed_at` の生の値と記録の秒で比べる（K6・K7） |
| 古い画面のまま押すと、前の記録を上書きで消す | 直したほうがよい | 押したら読み直し、違えば送らない（§4-6・K4b） |

## 13. 第2版の審査（クラウド・2026-12-04・REVISE）への答え

| 指摘 | 重さ | 直したところ |
|---|---|---|
| (2) 画面の取り方が ADR-1054 と違う（`useState`＋`api.get`） | 直さないと実装できない | `useApiQuery`・`refetch`・`useInvalidateApi` に変えた（§4-1・§4-6）。K3・K4b の試験の作りも合わせた（§7） |
| (3) `set〇〇Loading(true)` が新しいファイルで赤になる | 直さないと実装できない | 名前を `isRechecking`・`isSubmitting`、読み込みは `control.isLoading` にした（§4-1・K5） |
| (7) K6・K7 は回の始まりの時刻で秒が切り捨て。`ai_wake failed:` の行も記録に入る | 直したほうがよい | 「`changed_at` より後の最初の回」で判定する。60 秒は PO 承認の値なので変えず、61 秒以上は自分で○にせず PO に返す。K7 は `result=` を含む行だけ数える（§7） |
| (6) Callout は title が必須 | 小さい | `calloutTitle`・`noticeTitle` を足した（§4-3・§4-7） |
| (8) §6 の 403 の根拠の行・§4-0 の 5 の grep の書き方・§4-0 の 3 の行の消し方・SettingsHubPage の試験の行 | 小さい | 読む・止める口 `:115-130`、戻す口 `:133-147` に分けた。grep は `password_changed_at` などの別の列を除くと書き、/tmp の記録を根拠から外した。`_clear_control` と `ops_control_lock` を書いた。試験の行を `:41-53` にした |
| (9) 文言のキーが表に全部無い | 小さい | §4-7 にすべてのキーと ja/en を書いた |

## 14. 第3版の審査（クラウド・2026-12-04・REVISE）への答え

| 指摘 | 重さ | 直したところ |
|---|---|---|
| 1 小窓の見出し・口・danger を何から決めるかが無い。小窓の間に取り直されると逆の向きを送るおそれ | 直さないと実装できない | 押した時に向きを `pendingAction` に固定し、見出し・口・danger はその値だけで決める。小窓の間に状態が変わったら閉じて `stateChanged`（§4-1・§4-3・§4-6 の 0・4b・4c）。試験 K4c を足した（§7） |
| 2 試験で `useAuth`・`useSuperAdmin` を偽物にすると書いていない。get の回数が崩れる | 直したほうがよい | K0 に偽物の作りを書き、`/ops/control` への get だけを数える（§7） |
| 3 戻した後の最初の回が `ai_wake failed:` のときの K7 が決まっていない | 直したほうがよい | ×として PO に返す（60 秒の基準を緩めない）。failed の行の数と1行目を添える（§7 K7） |
| 4 取り直しの間に何を出すかが無い（ADR-1054:21） | 小さい | ボタンは `loading`、見出しの横に `Spinner size="sm"`。中身は消さない（§4-1・§4-3） |
| 5 `PageLayout` で包むかが無い | 小さい | 403 の表示も含めて `PageLayout navKey="nav.superAdminOpsHalt"` で包む（§4-3） |

## 15. 第4版の審査（クラウド・2026-12-04・APPROVE・小さい指摘 5 件）への答え

| 指摘 | 重さ | 直したところ |
|---|---|---|
| 1 送る失敗の文が小窓の後ろに隠れる。送っている間も Esc・×・背景で閉じる | 直したほうがよい | 失敗の文は小窓の中に `Callout warning` で出す。`isSubmitting` の間は `onCancel` で何もしない（§4-1・§4-3・§4-6 の 4c・K4） |
| 2 理由の入力をどこに持ち、いつ空にするかが無い | 小さい | `reason` の `useState` を足し、小窓を開く時に空にする（§4-1） |
| 3 最初の読み込みが失敗した時に、ボタンが halt と決まるおそれ | 小さい | `control.data` が無い間はボタンを出さない（§4-3） |
| 4 権限の判定中に「権限がありません」が一瞬出る | 小さい | 判定中は `LoadingBlock`（§4-4 の 6） |
| 5 変わった合図（ADR-1016）に触れていない | 小さい | 関連 ADR に足し、合図は足さないと明記（§4-6 の 6） |
