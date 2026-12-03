# 全停止スイッチの画面（止める・戻す）— 現在地の調べ（recon）

- 関連: ADR-1012（24時間保守）Decision 3・4、ADR-1039 Decision 5、ADR-144（UI ガバナンス）、ADR-027（i18n）
- 調べた日: 2026-12-04（JST）。根拠はすべて `git show origin/main:<path>`（fetch 後の origin/main）で読んだ
- 生の出力: Mac の `/tmp/CC報告ファイル/halt-ui/recon1.txt`〜`recon9.txt`
- PO の目標の承認: 2026-12-04 PO「1」（目標の案（１）〜（５）で進める）

## 1. 既存 ADR の検索

- `git grep -n "halt_all\|全停止" origin/main -- docs/adr` の該当:
  - `docs/adr/ADR-1012-ai-ops-247.md:27` 応急処置は「回数の上限と全停止スイッチを持つ」
  - `docs/adr/ADR-1012-ai-ops-247.md:28` 「回数の上限と全停止は保守 API の 1 か所で守る」
  - `docs/adr/ADR-1039-discord-pdca-agent-console.md:29` 「全停止は既存の `halt_all` を見る。…再開は super admin のログインだけ（§14-7）」
- 全停止の画面を決めた ADR は無い（上の検索で画面の記述 0 件）。
- `docs/handoff/ai-ops-247/design.md:130` は「PO が承認するときは super-admin 画面の障害記録で『承認』を押す」と書く。画面の部品は「既存の金型だけで作る」（同 :130・:143）。

## 2. 本番の裏側（API）— 変更は要らない

| 事実 | 根拠 |
|---|---|
| 状態を読む口 `GET /api/v1/ops/control`。返す項目は `halt_all`・`changed_at`・`changed_by`・`reason` の 4 つ。行が無いときは `halt_all=false`・他は null | `backend/app/routers/ops.py:747-764` |
| 止める口 `POST /api/v1/ops/control/halt`。本文は `reason`（1〜500 字・他の項目は拒否） | `backend/app/routers/ops.py:704-707`・`:767-773` |
| 戻す口 `POST /api/v1/ops/control/resume`。本文は同じ | `backend/app/routers/ops.py:776-782` |
| 読む口・止める口は `require_ops_reader`＝保守の合言葉 または 最高管理者のログイン | `backend/app/routers/ops.py:115-131`・`:747`・`:770` |
| 戻す口は `require_ops_super_admin`＝最高管理者のログインだけ。合言葉は 403 | `backend/app/routers/ops.py:133-147`・`:779` |
| `changed_by` は合言葉なら `ops_token`、ログインなら `super_admin:<users.id>` | `backend/app/routers/ops.py:721-724` |
| 書き込みは `public.ops_control` の id=1 の 1 行だけ（上書き） | `backend/app/routers/ops.py:710-718`、`migrations/20261016_100000_create_ops_incident_tables.sql:65-72・76` |
| 試験: 合言葉で止める→合言葉で戻すと 403→最高管理者でないログインで 403→最高管理者のログインで 200・`changed_by == "super_admin:777"` | `backend/tests/test_ops_router.py:355-395` |
| 3 つの口は画面更新の通知（SSE）の対象外 | `backend/app/realtime/topics.py:171-172` |
| 3 つの口は frontend の API の型の控えに既に載っている | `frontend/api-contract/openapi.json:57813`・`:57837`・`:57881` |

## 3. 通り道（nginx）

- app.salesanchor.jp の server（`nginx/nginx.conf:76`・`:91`）では、`/api/v1/ops/guard/` だけを 404 にし（`:303-305`）、ほかの `/api/` は backend へ渡す（`:307-320`）。→ 画面から `/api/v1/ops/control` へ届く。
- 画面の API 呼び出しは `/api/v1` を前に付ける（`frontend/src/lib/api.ts:32`）。

## 4. 全停止を見ている所（全数）

`git grep -n "halt_all\|/ops/control\|_is_halted" origin/main -- ':!docs' ':!backend/tests' ':!*.md'`（recon9.txt）の読み手は次の 3 つだけ:

1. 起こす係 `scripts/ops/ai_wake.py:137-138`・`:343-345`（止まると `result=halted`、指標 `salesanchor_ai_wake_halted` を 1 に・`:196-204`）
2. 応急処置係 `scripts/ops/first_aid.py:140-141`・`:337-338`・`:376`・`:387`（指標 `salesanchor_first_aid_halted`・`:251-259`）
3. 守衛の口 `backend/app/routers/ops_guard.py:195-196`・`:308`・`:445`

- ADR-1039:29 は誤り報告の側にも効かせると書くが、agent-console の `server`・`src`・`docs` に `halt_all`・`/ops/control` の文字は 0 件（`grep -rn`、recon の出力は空）。
- 止まっていることを知らせる鳴らす条件は無い（`monitoring/prometheus/alert_rules.yml` に `halted` の文字 0 件）。

## 5. 画面の側（frontend）

| 事実 | 根拠 |
|---|---|
| 保守（ops）の画面は 1 つも無い（`/ops/` を呼ぶ frontend のファイル 0 件） | recon6.txt |
| 最高管理者の「全体設定」は左の小さなメニュー＋右の中身の形。項目の正本は `frontend/src/pages/super-admin/settings/settingsNav.ts` | `frontend/src/pages/super-admin/settings/SettingsHubPage.tsx:1-3・36-53`、`frontend/src/pages/super-admin/settings/settingsNav.ts:1-3` |
| 全体設定は最高管理者でなければ「権限がありません」を出す | `frontend/src/pages/super-admin/settings/SettingsHubPage.tsx:26-34` |
| 道筋の登録は `frontend/src/App.tsx` の `/super-admin/settings` の子 | `frontend/src/App.tsx:327-343` |
| 見出しの正本は `frontend/src/config/routeTitles.ts`（1 行足す） | `frontend/src/config/routeTitles.ts:1-23` |
| 手本の画面: 消費税率（表示・追加・削除の確認の小窓） | `frontend/src/pages/super-admin/TaxRatesPage.tsx:1-60` |
| 使える金型: `Button`・`Badge`・`Callout`・`Card`・`SectionCard`・`Textarea`・`TextField`・`ConfirmModal`・`EmptyState`・`LoadingBlock`・`Stack`・`PageLayout` | `git ls-tree origin/main frontend/src/components/`（recon7.txt） |
| `ConfirmModal` は `message` に部品を入れられ（ReactNode）、`danger`・`confirmDisabled`・`confirmLoading` を持つ | `frontend/src/components/ConfirmModal.tsx:6-19` |
| ログイン中の人の印 `AuthUser.uid` は札の `sub`。`sub` は `str(users.id)` | `frontend/src/contexts/AuthContext.tsx:25-26・50`、`backend/app/auth/self_tokens.py:90`、`backend/app/auth/dependencies.py:61` |

→ `changed_by === "super_admin:" + uid` で「あなたが切り替えた」と分かる（新しいデータを持たない）。

## 6. 未確認

- U1: 名前（例「谷澤」）を出すには `changed_by` の数字から `users` を引く必要がある。今の口は数字しか返さない（`backend/app/routers/ops.py:754-755`）。→ 解決: PO 2026-12-04「1」で名前は出さず、「AIの合言葉」「あなた」「ほかの最高管理者」の 3 通りで出す（design §4-2）。
- U2: 本番の `public.ops_control` の今の行（2026-12-03 の台本では `halt_all=false`。`script3-out.txt`）。設計には影響しない。
