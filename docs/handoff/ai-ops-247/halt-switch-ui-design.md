# 全停止スイッチの画面（止める・戻す）— 設計

- 状態: 設計案 第2版（Opus 作成。第1版 `ac1def068` はクラウドの審査で REVISE。§12 で全部の指摘に答えた。PO の実装承認はまだ）
- 現在地: `docs/handoff/ai-ops-247/halt-switch-ui-recon.md`（以下 recon）
- 関連 ADR: ADR-1012（Decision 3・4: 全停止は保守 API の 1 か所）、ADR-1039 Decision 5（再開は super admin のログインだけ）、ADR-1010（API の形の正本は FastAPI のスキーマ・手書きの型を新しく作らない）、ADR-1071（失敗の文に次にすることを書く）、ADR-144（金型）、ADR-067（デザイントークン）、ADR-027（i18n）
- PO の決定:
  - 2026-12-04「1」: 目標の案（１）〜（５）で進める
  - 2026-12-04「1」: 「誰」は「AIの合言葉」「あなた」「ほかの最高管理者」の 3 通りで出す（名前は出さない・写しを作らない）
  - 2026-12-04「1」: クラウドで設計審査 → 合格なら設計書の PR

## 1. 目的（PO の言葉）

全部を止めるスイッチを、しんごさんが画面で止めて、画面で戻せるようにする。今は戻す手段が最高管理者のログインの API だけで、画面が無い（recon §2・§5）。このため 4b の V4（止める確かめ）を省いた。

## 2. 対象と対象外

- 対象:
  1. 新しい画面 `frontend/src/pages/super-admin/OpsHaltPage.tsx`（＋試験 `OpsHaltPage.test.tsx`）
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
| 状態の正本 | `public.ops_control` id=1 | 同じ（画面は読んで出すだけ。写しを持たない） |
| 返り値の型 | 3 つの口とも 200 の型が空（`openapi.json` の schema が `{}`） | `OpsControlState` の 1 つ。画面は生成された型を使う |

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

   - `datetime` は既に import 済み（`ops.py:14`）。`BaseModel` も同じ（`ops.py:20`）。
   - null を許す理由: 行が無いとき `halt_all=False`・他は null を返す（`ops.py:763`）。`reason` は表でも null 可（`migrations/20261016_100000_create_ops_incident_tables.sql:70`）。
2. 3 つの口の飾りに `response_model=OpsControlState` を足す。変えるのはこの引数だけ:
   - `ops.py:747` `@router.get("/ops/control", response_model=OpsControlState, dependencies=[Depends(require_ops_reader)])`
   - `ops.py:767` `@router.post("/ops/control/halt", response_model=OpsControlState)`
   - `ops.py:776` `@router.post("/ops/control/resume", response_model=OpsControlState)`
   - 関数の中身・SQL・権限は変えない。
3. 試験 `backend/tests/test_ops_router.py` に 1 件足す。GET・halt・resume の返り値のキーがちょうど `{"halt_all","changed_at","changed_by","reason"}` の 4 つで、行が無いときの GET が `{"halt_all": False, 他は None}` であること。既存の試験（`:355-395`）はそのまま通ること。
4. `cd backend && ENVIRONMENT=test python -m tools.export_openapi ../frontend/api-contract/openapi.json` で作り直してコミットする（CI `api-contract-check.yml:38・53-56` が差を赤にする）。差は ops/control の 3 つの口の 200 と `OpsControlState` の追加だけであること。
5. ほかの読み手への影響: 返り値を読むのは起こす係（`scripts/ops/ai_wake.py:137-138`）と応急処置係（`scripts/ops/first_aid.py:140-141`）で、どちらも `halt_all` だけを読む。`changed_at` を読む所は無い（`git grep -n changed_at origin/main -- scripts backend/app frontend/src` の該当は ops.py の SQL だけ。`/tmp/CC報告ファイル/halt-ui/rev2.txt`）。時刻の文字の細部（末尾が `+00:00` か `Z` か）が変わっても読み手に影響しない。守衛の口は DB を直接読む（`ops_guard.py:195-196`）ので影響しない。

### 4-1. 配線（SSOT）

- 型: `import type { components } from "../../api/generated/schema"`。状態は `components["schemas"]["OpsControlState"]`、送る本文は `components["schemas"]["OpsControlChange"]`（既存の使い方の例: `frontend/src/pages/inventory/OwnInventoryPage.tsx:11`）。手書きの interface は作らない。
- 読む: `api.get<OpsControlState>("/ops/control")`（`frontend/src/lib/api.ts:32` の前置き `/api/v1` が付く）。返り値の 4 項目をそのまま画面の状態にする。
- 止める: `api.post("/ops/control/halt", { reason })`。戻す: `api.post("/ops/control/resume", { reason })`（`ops.py:767-782`）。返り値は同じ 4 項目（`ops.py:716`・`:744`）なので、成功したらその返り値で画面の状態を置き換える。
- 画面の中で新しい値を作らない。保存は API だけ。localStorage 等に写さない。
- 取り方の手本は消費税率の画面（`frontend/src/pages/super-admin/TaxRatesPage.tsx`：`useState`＋`api.get` を開いたときに 1 回）。

### 4-2. 「誰」の出し方（PO「1」）

`changed_by`（`ops.py:721-724`）と、ログイン中の人の `useAuth().user.uid`（`frontend/src/contexts/AuthContext.tsx:25-26・50・136`。`uid` は札の `sub`＝`str(users.id)`・`backend/app/auth/self_tokens.py:90`）を比べるだけ。

| `changed_by` | 出す文言のキー |
|---|---|
| `"ops_token"` | `superAdmin.opsHalt.byOpsToken`（AIの合言葉） |
| `"super_admin:" + user.uid` と一致 | `superAdmin.opsHalt.byYou`（あなた） |
| `"super_admin:"` で始まりそれ以外 | `superAdmin.opsHalt.byOtherSuperAdmin`（ほかの最高管理者） |
| `null`（一度も切り替えていない） | 値を渡さない → 金型が「未登録」を出す（`ReadOnlyField.tsx:22-25`） |
| 上のどれでもない文字 | `superAdmin.opsHalt.byUnknown`（不明） |

### 4-3. 画面の部品（金型だけ。新しい CSS ファイルは作らない）

| 場所 | 金型 | 根拠 |
|---|---|---|
| 全体 | `SectionCard`（title=見出し） | `frontend/src/components/SectionCard.tsx:15-24` |
| 縦の並び | `Stack`（gap はトークン段階） | `frontend/src/components/Stack.tsx:4-5・25` |
| 今の状態 | `ReadOnlyField` の value に `Badge`。動いている=`variant="success"`・止めている=`variant="danger"` | `ReadOnlyField.tsx:14-20`、`Badge.tsx:16` |
| いつ・誰が・なぜ | `ReadOnlyField` 3 つ。いつ は既存の `formatDate(iso, i18n.language)`（日本時間・分まで・`frontend/src/features/tcg-analysis-review/formatDateTime.ts:2-12`。super-admin の `MetaReviewPage.tsx` が既に同じものを使う） | 同上 |
| 止まる物の説明 | `Callout variant="info"`（起こす係・応急処置係・守衛の受け口が止まる／戻せるのは最高管理者だけ） | `Callout.tsx:13・25`、recon §4 |
| ボタン | 動いている時は `Button variant="danger"`「止める」、止めている時は `Button variant="primary"`「戻す」。1 画面に 1 個だけ出す | `Button.tsx:7・13` |
| 確かめの小窓 | `ConfirmModal`。開くときに §4-6 の読み直しをする。message の中に、読み直した今の記録（いつ・誰が・なぜ を `ReadOnlyField` で）と `Textarea`（label=理由・`maxLength={500}`）。理由が空白だけの間と読み直しの間は `confirmDisabled`。送っている間は `confirmLoading`。止める時だけ `danger` | `ConfirmModal.tsx:6-19`、`Textarea.tsx:28-29`、`ops.py:707`（1〜500 字） |
| 読み込み中 | `LoadingBlock` | `docs/CC_UI_GOVERNANCE.md:27` |
| 失敗・状態の変化 | `Callout variant="warning"`。文言は §4-7 の表のとおり | TaxRatesPage の `errorText` と同じ作り（`TaxRatesPage.tsx:50-60`） |

- 色・余白の直値、生の `<textarea>`・`<button>`、`ui-allow` は 0 件にする。

### 4-4. 足す場所（1 行ずつ）

1. `frontend/src/pages/super-admin/settings/settingsNav.ts`: `SETTINGS_OPS_ITEMS = [{ key: "ops-halt", labelKey: "nav.superAdminOpsHalt" }]` を足す。
2. `frontend/src/pages/super-admin/settings/SettingsHubPage.tsx:36-53`: `groups` に組 `superAdmin.settings.groupOps`（保守）を足し、`allKeys` に `SETTINGS_OPS_ITEMS` を含める。
3. `frontend/src/App.tsx:327-343` の `/super-admin/settings` の子に `<Route path="ops-halt" element={<OpsHaltPage />} />`。
4. `frontend/src/config/routeTitles.ts`: `"/super-admin/settings/ops-halt": "nav.superAdminOpsHalt"`。
5. `frontend/src/locales/ja.json`・`en.json`: `nav.superAdminOpsHalt`・`superAdmin.settings.groupOps`・`superAdmin.opsHalt.*` を同じキーで足す（ADR-027）。失敗の文は §4-7 の文をそのまま使う。
6. 画面の中でも `useSuperAdmin()` で 403 の表示（TaxRatesPage と同じ二重の守り）。
7. `SettingsHubPage.test.tsx` の組と項目の数の確かめ（`:41-45`）に、組「保守」と 1 項目を足す。

### 4-5. 触らない範囲

`backend/` のうち §4-0 の 3 か所（型 1 つ・飾りの引数 3 つ・試験 1 件）以外の全部・`migrations/`・`nginx/`・`scripts/ops/`・`monitoring/`・ほかの設定項目・金型の中身（`frontend/src/components/*`）。

### 4-6. 古い画面のまま押したときの守り

`ops_control` は id=1 の 1 行の上書きで、前の `changed_by`・`reason` は消える（履歴はサーバーのログ `ops.py:743` だけ）。古い画面で押すと、ほかの人の記録を知らずに消してしまう。

1. ボタンを押すと、小窓を開く前に `GET /ops/control` を 1 回読み直す（読み直しの間は小窓の確定を押せない）。
2. 読み直した `halt_all` が画面の `halt_all` と違うとき: 小窓を開かずに画面の状態を読み直した値で置き換え、`superAdmin.opsHalt.stateChanged` を出す。何も送らない。
3. 同じとき: 小窓に読み直した今の記録（いつ・誰が・なぜ）を出し、「この記録は上書きされます」（`superAdmin.opsHalt.overwriteNote`）を添える。
4. 読み直しと送る間の数秒に、ほかの人が切り替える場合は残る。API は上書きで、同じ向きに何度送っても結果は同じ（`ops.py:710-718`）。逆向きに切り替わっていた場合も、送った後の返り値で画面が正しい状態に置き換わる。

### 4-7. 文言（失敗・状態の変化）

`check:error-text-next-action`（`frontend/package.json:48` の `check:all` に入る。`frontend/scripts/check-error-text-next-action.js:28-29`）は、ja の文が /失敗|エラー|できません/ に当たるのに /もう一度|お試し|連絡|確認して|ください/ が無いと赤にする。下の文はすべて通る。例外の表（`error-text-next-action-baseline.json`）は触らない。

| キー（`superAdmin.opsHalt.` の後） | いつ | ja | en |
|---|---|---|---|
| `errorLoad` | 開いたときの読み込み・小窓の前の読み直しが失敗 | 今の状態の読み込みに失敗しました。ページを再読み込みして、もう一度お試しください。 | Could not load the current state. Reload the page and try again. |
| `errorForbidden` | 送って 403 | 最高管理者のログインでないため、切り替えできません。最高管理者でログインし直してください。 | You cannot switch this because you are not signed in as a super admin. Sign in again as a super admin. |
| `errorInput` | 送って 422 | 理由を送れませんでした。理由を1〜500字で入れて、もう一度お試しください。 | The reason was not accepted. Enter 1 to 500 characters and try again. |
| `errorGeneric` | それ以外の失敗 | 切り替えに失敗しました。少し待って、もう一度お試しください。続くときは担当エンジニアに連絡してください。 | Could not switch. Wait a moment and try again. If it keeps failing, contact the engineer in charge. |
| `stateChanged` | §4-6 の 2 | 画面を開いている間に状態が変わりました。最新の状態を確認してから、もう一度押してください。 | The state changed while this page was open. Check the latest state, then press the button again. |
| `overwriteNote` | §4-6 の 3 | この記録は上書きされます。 | This record will be overwritten. |

## 5. 代わりの案と選んだ理由

| 案 | 採らない理由 |
|---|---|
| 新しいトップのメニュー「保守」を作る | 最高管理者の入口が増える。全体設定（左メニューの組）に 1 組足す方が既存の形（ADR-149・hub-shell）に沿う |
| 「誰」に名前を出す | PO「1」で対象外。backend の変更と試験が増える |
| 戻すだけの画面 | PO「1」（目標の案）で止める・戻すの両方 |
| 返り値の型を画面で手書きする（backend を変えない） | ADR-1010 Decision 1（手書きの型を新しく作らない・Accepted）とぶつかる。backend の差は型 1 つと引数 3 つで小さい |
| 送るときに「前の状態」を API に渡し、違えば 409 で断る | 断る口を作るには backend の SQL と試験の変更が要り、今回の目的より大きい。§4-6 の読み直しで、古い画面で押す場面の大半を防げる |

## 6. 危険と対処

| 危険 | 対処 |
|---|---|
| 間違って止める（止めている間は応急処置係も止まる・recon §4） | 確かめの小窓＋理由が必須。止めている間は Badge「止めている」。止まる物を Callout で先に書く |
| 止めたことに誰も気づかない（鳴らす条件が無い・recon §4） | 今回は画面で見える所まで。知らせは §9 の別テーマ |
| 最高管理者でない人が開く | 全体設定の入口で拒否（`SettingsHubPage.tsx:26-34`）＋画面でも拒否＋API でも 403（`ops.py:133-147`・試験 `test_ops_router.py:355-395`） |
| 古い画面のまま押して、ほかの人の記録を上書きする | §4-6 の読み直し。読み直しと送る間の数秒は残る（§4-6 の 4） |
| 型を付けた後、返り値が型に合わず 500 になる | 型は表の列と同じ（`migrations/20261016_100000_create_ops_incident_tables.sql:65-72`）で、行が無い時の null も許す。§4-0 の 3 の試験で、行が有る時と無い時の両方を確かめる |

## 7. 受入条件

| 基準 | 検証方法 |
|---|---|
| K1 最高管理者には全体設定の左メニューに組「保守」と項目「AI保守の止めスイッチ」が出る。最高管理者でなければ画面は「権限がありません」 | vitest（`useSuperAdmin` を true/false にして描画・`SettingsHubPage.test.tsx` の組と項目の数）＋本番で PO の目視 |
| K2 4 項目（状態・いつ・誰・なぜ）が出る。誰は §4-2 の 5 通りすべてで期待の文言 | vitest（`changed_by` を 5 通り与える） |
| K3 理由が空なら確定を押せない。入れて押すと止める/戻すの口に `{reason}` を 1 回だけ送り、返り値で画面が切り替わる | vitest（`api.post` の呼ばれ方と回数・画面の Badge） |
| K4 失敗のとき（403・422・500・読み直しの失敗）に §4-7 の文言が出て、状態は変わらない | vitest |
| K4b 小窓を開く前の読み直しで `halt_all` が違えば、`api.post` は 0 回で、画面が読み直した状態になり `stateChanged` が出る | vitest（`api.get` の 2 回目に逆の値を返す） |
| K5 金型以外の部品・色/px の直値・`ui-allow` が 0 件。ja/en のキーが同じ。`check:error-text-next-action` が緑で、例外の表に変更 0 | CI（`check:all`・UI ガバナンス検査・i18n 検査）＋ PR の差分の grep |
| K5b 3 つの口の 200 の型が `OpsControlState`。画面に手書きの interface が 0 件 | CI（`api-contract-check.yml`）＋ §4-0 の 3 の pytest ＋ PR の差分の grep（`interface OpsControl` が 0 件） |
| K6 本番で PO が画面から止めると、1 分以内に起こす係の記録に `result=halted` が出る（PO 承認の目標（４）の値）。指標 `salesanchor_ai_wake_halted` も 1 になる | PO の `!` 台本が `GET /ops/control` の `changed_at` の生の値（秒まで）と、`/tmp/ai-wake.log` の行の時刻（UTC 秒まで・`scripts/ops/ai_wake.py:340`）を読み、「`changed_at` の後で最初の `result=halted` の行の時刻 − `changed_at` ≦ 60 秒」を数で出す。画面の時刻（分まで）は使わない。指標は Opus が Grafana（読むだけ）で読む（`ai_wake.py:196-204`） |
| K7 戻すと、1 分以内に記録が `result=halted` 以外に戻り、指標が 0 に戻る | K6 と同じ台本で「戻した `changed_at` の後で最初の `result=halted` 以外の行の時刻 − `changed_at` ≦ 60 秒」 |
| K8 K6・K7 の間に、ほかの指標の悪化（AIWake・FirstAid の鳴らす条件）が 0 件 | Grafana の `ALERTS` |
| K9（参考） 止めている間、起こした行（wake）の件数が増えない | 台本で止める前と戻す直前に `/ops/events?kind=ai&round_step=wake` の件数を数える（4b の台本3と同じ読み方・`~/CC報告ファイル-keep/ai-wake-4b/script3.sh:100-102`）。あわせて起こす候補があったかを記録する。候補が 0 件なら K9 は「止めなくても増えない」ので、V4 の判定には使わない |

V4（`docs/handoff/ai-ops-247/card-stage4-bin4.md:213`「全停止を入れた 2 分間、wake が増えない。外した後に動き出す」）の判定:

- 前半「2 分間 wake が増えない」: 止めている間の記録が、続けて 2 行以上すべて `result=halted` であること（2 分以上）。起こす係は全停止を見ると、起こす候補を探す前に終わる（`ai_wake.py:343-346` で返る。候補を探すのは `:349`）。なので `result=halted` の行は「その回は wake を作っていない」ことを示す。K9 は候補が有った時だけ補強に使う。
- 後半「外した後に動き出す」: K7。
- 前半と後半と K6・K8 が○なら、V4 も済んだと扱う。

## 8. 計画（便）

- 便1（1 PR）: §4 をすべて（backend の型 1 つ＋試験 1 件＋`openapi.json`＋frontend）。危険パス（`migrations/`・`deploy.yml`・本番 `scripts/`）を含まないので ADR-136 の GO 記録の対象外。main に入ると本番に反映される。
- 本番での確かめ: 反映後、PO が画面で「止める」→ 2〜3 分待つ（その間、応急処置係も止まる）→ PO が「戻す」→ PO が `!` で K6・K7・K9 の台本を流す → Opus が K6〜K9 と指標を読む。

## 9. 継続（維持の仕組み）と別テーマ

- 守り手: 試験 `OpsHaltPage.test.tsx`（K1〜K4b）・pytest（§4-0 の 3）・CI の `api-contract-check`・UI ガバナンス／i18n・`check:error-text-next-action`（K5・K5b）。backend の権限は既存の `test_ops_router.py:355-395`。
- 別テーマの候補（今回は作らない・PO 判断）:
  - 止めたままを知らせる鳴らす条件（例: `salesanchor_ai_wake_halted == 1` が 30 分続く）
  - agent-console の誤り報告の側も全停止を見る（ADR-1039:29 と実物の差・recon §4）
  - 切り替えの履歴を表に残す（今はサーバーのログだけ・§4-6）

## 10. 外部事例

不要。理由: 既存の API に画面と返り値の型を付けるだけで、仕組みの選び方の判断が無い。全停止スイッチそのものの根拠は `docs/handoff/ai-ops-247/design.md:159`（AWS 2025-10）で既に記録済み。

## 11. 自己審査（Architect・同じ AI による審査。独立の第二者審査ではない）

- 判定: APPROVE（設計合格）。クラウドの再審査を受ける。
- 根拠:
  - 口・権限・返り値・試験・通り道を実物の行で確かめた（recon §2・§3）。backend の変更は型と引数だけで、返す中身・権限・SQL は変えない（§4-0）。
  - データの写しを作らない（§4-1・§4-2）。画面の状態は API の返り値だけ。型は生成物だけ。
  - 使う部品はすべて既存の金型で、ファイルの行を示した（§4-3）。新しい CSS・新しい金型は 0。
  - 受入条件はすべて試験か観測値で○×が付く（§7）。時刻は秒まである元どうしで比べる。
- 未解決: なし。
  - first_aid の cron が毎分かは、カード（`card-stage3-bin-g.md:1119`）の記載で、本番の crontab は今回見ていない。K6〜K9 の判定は起こす係の記録・指標と wake の件数だけで決まるので、設計の合否には効かない。

## 12. 第1版の審査（クラウド・2026-12-04・REVISE）への答え

| 指摘 | 重さ | 直したところ |
|---|---|---|
| 返り値の型が無く、画面で手書きすると ADR-1010 とぶつかる | 直さないと実装できない | 案 (b) を採った。backend に `response_model` を足す（§4-0）。画面は生成型だけ（§4-1・K5b） |
| 失敗の文が `check:error-text-next-action` に掛かる | 直さないと実装できない | ja/en の文を全部書いた（§4-7・K5） |
| K9 は起こす候補が無いと止めなくても○になる | 直したほうがよい | K9 を参考に下げ、V4 は `result=halted` の行と K7 で判定（§7） |
| 画面の時刻は分までで 1 分以内を測れない | 直したほうがよい | `changed_at` の生の値と記録の秒で比べる（K6・K7） |
| 古い画面のまま押すと、前の記録を上書きで消す | 直したほうがよい | 押したら読み直し、違えば送らない（§4-6・K4b） |
