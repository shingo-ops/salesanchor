# recon — AI の使い所の一覧と、会社ごとの選択

**仕事名**: ai-tenant-choice
**日付**: 2026-12-28
**対象ADR**: ADR-1096・ADR-1058（関連: ADR-1056・1004・027・067・072・144・1063・1037）
**担当**: architect

起点: origin/main `1b5afbf38`。行番号はこの時点のもの。

## 1. 求め（PO・2026-12-28）

- 「今の翻訳に使う AI: Gemini（gemini-3.5-flash-lite）→これは在庫解析に使用しているgeminiか？AIの使い所も見える化してどのAIを使用するかを選択できるようにしたいが理解できるか？」
- 示した3案のうち「1,」を選択。案1の文: 翻訳と秘書を会社ごとに選べるようにする。在庫の解析は、今の AI の表示だけにする。設定の保存先は今の1か所のままにし、新しく増やさない。
- 同じ返事で、推測の禁止・DB と配線の正本を分散させないこと・金型の遵守と、マージ・配備までの完走が頼まれた。

## 2. AI を呼ぶ所（全部）

| 使い所 | 呼ぶ所 | 今の担当の決まり方 |
|---|---|---|
| 翻訳（受信・受信の取り直し・送信） | `backend/app/services/message_translator.py`（830・839・1051 行） | 担当表。会社の行 → 全社の行 |
| チャット秘書の読み取り | `backend/app/routers/assistant.py:271` | 担当表。**全社の行だけ**（会社の番号を渡していない） |
| 秘書の声（読み上げ） | `backend/app/services/secretary_tts.py:105` | Google の読み上げに固定。担当表の外 |
| 在庫の解析 | `backend/app/services/gemini_extraction_svc.py:257` | コードに固定（gemini-3.1-flash-lite）。担当表の `line_extraction` の行と同じ値 |

ほかに、手で動かす測定の道具が2つある（`backend/app/tools/prompt_ab.py`・`backend/app/tools/reextract_v6_with_v102.py`）。会社の画面には出さない。

## 3. 保存先（正本）

- 選択肢: `public.ai_job_choices`。全社の担当: `public.ai_job_assignments`。会社の担当: `public.ai_job_tenant_assignments`。変えた記録: `public.ai_job_assignment_history`。
- 会社の担当の表は、job_key の CHECK が翻訳の3つだけ（`migrations/20261223_100000_create_ai_job_tenant_assignments.sql`）。秘書の行は今は入らない。
- 読む所は `backend/app/services/ai_assignment.py:41` の `get_ai_assignment` 1か所。
- 会社の行を仕事で絞らずに読む SQL が3つある（同ファイル 137・155・167 行）。秘書の行が入ると、次の2つは翻訳の判断に混ざる。
  - 137 行: 運営の画面の「会社ごとの翻訳」に秘書の行が混ざる。
  - 167 行: 翻訳の行が無くても「会社の行がある」と読み、要らない行を書く。
  - 155 行は、消そうとする鍵を使う仕事があるかを見る。全部の仕事を見るのが正しいので、このまま。
- 制約の名前は `migrations/20261024_100300_create_ai_cloud_views.sql:27` が文の中で参照する。名前は変えない。

## 4. 権限と文脈

- 会社の画面: `GET /integrations/ai` は `erp.view`、鍵の書き込みは会社の管理者（`backend/app/routers/ai_accounts.py:187`・`:206`）。会社の番号はログイン中の会社だけから取る。
- 担当の切り替えは、今はスーパー管理者の口だけ（`backend/app/routers/super_admin_ai_jobs.py:458`）。
- `change_tenant_translation`（`backend/app/services/ai_assignment.py:377`）は、鍵の有無を `credential_tenants` で読む。これは運営の文脈が無いと例外になる（`backend/app/services/ai_credentials.py:111`）。`list_status` は逆に、会社の文脈が無いと例外になる（同 `:76`）。
- `tenants` の読み取りは誰でもできる決まり（`migrations/20261016_170000_add_tenants_write_rls.sql`）。`tenant_features` は会社の文脈なら自社の行を読める（`backend/app/routers/ai_accounts.py:296` が今そう読んでいる）。

## 5. 本番の今の値（2026-12-28 に読み取りだけで確認）

- 全社: 翻訳3つ = gemini-3.5-flash-lite、解析 = gemini-3.1-flash-lite、秘書 = codex / gpt-5.6-terra。
- 会社の行: 会社1と4に翻訳の3つずつ、計6行（全部 gemini）。
- 秘書の選択肢: claude / sonnet、codex / gpt-6-luna・gpt-5.6-terra・gpt-5.6-luna。
- 秘書の入口の印 `secretary_chat` と月額の印 `codex_subscription` は、どちらも会社1と4だけで有効。
- 秘書の容器は2つとも healthy。Claude の容器の ready は**未確認**（中で確かめる道具が無かった）。

## 6. 既存の決まり

- ADR-1058: 担当の正本は DB。読む所は1か所。選択肢を足すのは migration だけ。
- ADR-1096: 会社の登録があればそれだけを使う。失敗しても黙って替えない。前の設計は「切り替えを会社の管理者に開くこと」を対象外にしていた（`docs/handoff/ai-tenant-accounts/design.md` §1）。今回、PO の決定でここを変える。
- `backend/app/ops/tenant_rls_allowlist.py:49`・`:53` の理由文は「スーパー管理者の口だけ」と書いている。口が増えるので書き直しが要る。

## 7. 未確認

- Claude の容器が本番で ready か。実装後の一覧の表示で分かる。
- 会社ごとに秘書の担当を変えた時の答えの質。秘書の試験（ADR-1056）は全社の担当で行われた。

## 8. 追補の調べ（2026-12-28。origin/main f991cf2cc）

| 事実 | 根拠 |
|---|---|
| 表は金型 | `frontend/src/pages/integrations/AiUsesSection.tsx:192` の `DataTable` |
| 枠は金型でない | 同じファイルの 95 行と 190 行、`frontend/src/pages/integrations/AiAccountsPage.tsx` の 175 行と 399 行の `className="card"` |
| 余白を消している決まり | `frontend/src/components.css:211` と `frontend/src/components.css:220` の `padding: var(--space-2) 0` |
| 見出しつきの枠の金型 | `frontend/src/components/SectionCard.tsx:24` |
| 並びの金型 | `frontend/src/components/Stack.tsx:25` |
| 解析の行を作る所 | `backend/app/routers/ai_accounts.py` の `_uses()` の最後 |
| 運営の画面は別の口 | `frontend/src/pages/super-admin/components/AiJobsSection.tsx:421` の表が、運営の口の全部の行を出す |

本物の CSS で表だけを再現し、ブラウザの計算値を読んだ: 今の枠は左右 0px、金型の枠と4番の直しでは左右 16px。
