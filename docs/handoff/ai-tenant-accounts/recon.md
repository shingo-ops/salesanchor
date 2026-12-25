# recon — 会社ごとの AI アカウントの登録

**仕事名**: ai-tenant-accounts
**日付**: 2026-12-25
**対象ADR**: ADR-1096（関連: ADR-1058・1056・1062・1004・110・125・128・025・027・067・141・144・1063）
**担当**: architect

## 1. 求め（PO・2026-12-25）

- 「テナント001とテナント004でそれぞれ別のアカウントが登録できるようにする、geminiも同様にそれぞれでアカウントが登録できるようにする、今後他のテナントがAPIを繋ぐときもそれぞれのテナントが自分のOpenAIのAPIを登録できるようにDBを設計して進めてくれ」
- 「他社が使用する場合はAPIで使用する形にする」
- 同じ求めの中で、推測の禁止・DB と配線の正本を分散させないこと・金型とデザイントークンの遵守が指定され、PR のマージと配備までの実行が頼まれた。

## 2. 今の作り（origin/main 8d76caa19 を読んだ）

## file:line 引用表

| 引用先 `path:line` | 確認内容 |
|---|---|
| `backend/app/services/ai_assignment.py:41` | 担当を読む関数。会社の行を先に、無ければ全社の行 |
| `backend/app/services/ai_assignment.py:121` | 会社ごとに替えられる仕事は翻訳の3つ |
| `backend/app/services/ai_assignment.py:126` | 会社が選べる AI は codex と gemini だけ |
| `backend/app/services/ai_assignment.py:286` | 会社の担当の切り替え。3行そろわない会社は見つからない扱い |
| `backend/app/services/gemini_route.py:66` | Gemini の Client を作る所。鍵は環境変数の1つだけ |
| `backend/app/services/gemini_route.py:207` | 翻訳が使う非同期の呼び出し。もう1つの道へ替える時に Client を作り直す |
| `backend/app/services/message_translator.py:99` | 共通の鍵が無いと翻訳を止める |
| `backend/app/services/message_translator.py:501` | 月額 ChatGPT の翻訳。commit してから容器を待つ |
| `backend/app/services/message_translator.py:644` | Gemini の和訳は会社の予算を先に見る |
| `backend/app/services/message_translator.py:860` | Gemini の英訳も会社の予算を先に見る |
| `backend/app/services/llm_budget.py:174` | 使用の記録の sdk の写し。openai は無い |
| `backend/app/services/llm_budget.py:225` | 料金表に無いモデルの費用は空になる |
| `backend/app/services/translation_errors.py:1` | 翻訳の失敗の合図の正本 |
| `backend/app/services/codex_agent.py:34` | 容器への頼みの1か所 |
| `backend/app/routers/assistant.py:260` | 秘書は会社の番号を持っているが、容器へは渡していない |
| `backend/app/routers/super_admin_ai_jobs.py:179` | 管理画面の Gemini の○×は共通の鍵だけを見る |
| `secretary-codex/server.mjs:20` | 容器のログインの置き場は1つだけ |
| `secretary-codex/server.mjs:40` | 知らない欄がある頼みは断る |
| `secretary-codex/server.mjs:163` | /health はログインの有無と更新の時刻だけ返す |
| `secretary-codex/server.mjs:292` | codex に渡す環境は PATH・CODEX_HOME・HOME だけ |
| `secretary-codex/Dockerfile:12` | 翻訳の指示文は容器だけが持つ |
| `migrations/20261103_120000_create_ai_job_assignments.sql:1` | 選択肢・担当・記録の表 |
| `migrations/20261223_100000_create_ai_job_tenant_assignments.sql:1` | 会社の担当の表 |
| `migrations/20261117_100100_add_llm_usage_tts_characters.sql:1` | sdk の CHECK を足した前例 |
| `migrations/20261017_130100_create_ai_ro_views.sql:24` | AI 用の窓は `_encrypted` で終わる列などを自動で外す |
| `migrations/20260627_120000_add_tenant_features_table.sql:6` | 会社ごとの機能の印の表 |
| `migrations/20261113_100000_create_secretary_rules.sql:91` | 会社ごとの RLS の手本 |
| `backend/app/services/carrier_credentials.py:67` | 会社ごとの鍵の前例。値を返さずヒントだけ |
| `backend/app/services/encryption.py:100` | 暗号化の正本 |
| `backend/app/routers/integrations.py:369` | 鍵の登録は会社の管理者だけ |
| `backend/app/auth/dependencies.py:651` | 会社ごとの機能の印を確かめる所 |
| `backend/app/middleware/rate_limit.py:55` | 回数を数える所。Redis が無い時は通す |
| `frontend/src/pages/integrations/PaypalIntegrationPage.tsx:1` | 連携の画面の前例 |
| `frontend/src/pages/super-admin/components/AiJobsSection.tsx:1` | スーパー管理の担当の画面 |

わかったこと: 担当は会社ごとに選べるが、アカウントは Gemini も ChatGPT も全社で1つ。会社ごとに分ける場所が無い。

## 3. 本番の今（2026-12-25 20:30 JST・読み取りだけ）

- 会社は5つ。翻訳の会社の行は1と4だけで、どちらも gemini / gemini-3.5-flash-lite。
- 秘書の担当は全社で codex / gpt-5.6-terra。
- 月額 ChatGPT での翻訳の記録は0件。

## 4. ログインの道具の実物（クラウドで固定の版 0.162.1 を動かした。ログインはしていない）

- `codex app-server` は1行1つの JSON を標準入出力でやりとりする。`initialize` の前の頼みは「Not initialized」で断られる。
- `account/login/start` の種類に `chatgptDeviceCode` がある。答えは type・loginId・userCode・verificationUrl。完了は `account/login/completed`（success・error・loginId）。取り消しは `account/login/cancel`。
- CODEX_HOME を別々の空の置き場にすると、どちらも未ログイン（account は null）と答える。置き場が無いと終了コード1で落ちる。

## 5. OpenAI API の資料（Context7・2026-12-25）

- Responses API は `store` を省くと答えを保存する。`text.format` の json_schema と strict で形を決められる。
- `max_output_tokens` は考える分も含み、足りないと `status: incomplete`。
- 401 は鍵の間違い、429 は回数の制限と残高不足（insufficient_quota）の両方。
- `GET /v1/models/{model}` で、文を作らずにその鍵でモデルが見えるかを確かめられる。

## 不明点リスト

| # | 不明点 | 解消方法 | 状態 |
|---|---|---|---|
| 1 | 本番のサーバーから api.openai.com に届くか | 届かなくても害が無い（鍵の登録が「届かない」で断られるだけ）。最初の登録の時の確かめで分かる | 設計は両方の場合を決めてある |
| 2 | ログインの処理のメモリが容器の上限 512MB に収まるか | 便 C の試験場で測り、数を PR に書く。超えたら C を止めて設計に戻す | 便 C の合格条件 |
| 3 | OpenAI API での訳の質 | 会社の鍵が無いと測れない。最初に使う会社が決まった時に、切り替える前に測る | 切り替えはスーパー管理者だけなので勝手に始まらない |

設計を止める未解決: 0件
