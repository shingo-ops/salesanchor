B の報告

- 受領確認: カード B を受領
- 状態: **DONE**
- 枝: `release/ai-tenant-accounts-b-openai`
- コードの先頭の SHA: `7adebd9dad0c375ee1e7bfee07f656bb8e30ad50`（この報告はその次の commit）

## 1. git diff --stat（`git diff --stat=120 origin/main...HEAD` の生出力。報告の commit の前）

```
 backend/app/routers/ai_accounts.py                               |  54 ++--
 backend/app/routers/super_admin_ai_jobs.py                       | 111 +++++--
 backend/app/services/ai_assignment.py                            | 164 +++++++++--
 backend/app/services/ai_credentials.py                           | 121 +++++++-
 backend/app/services/llm_budget.py                               |   3 +-
 backend/app/services/message_translator.py                       | 170 ++++++++---
 backend/app/services/openai_translate.py                         | 146 +++++++++
 backend/app/services/translation_errors.py                       |  21 ++
 backend/app/services/translation_prompts/__init__.py             |   1 +
 backend/app/services/translation_prompts/compose.py              |  52 ++++
 backend/tests/test_ai_credentials_pg.py                          |  12 +-
 backend/tests/test_llm_usage_isolated.py                         |   4 +-
 backend/tests/test_openai_translation_pg.py                      | 748 +++++++++++++++++++++++++++++++++++++++++++++++
 backend/tests/test_secretary_voice_pg.py                         |   7 +
 backend/tests/test_super_admin_ai_jobs.py                        |   5 +-
 backend/tests/test_translation_compose.py                        |  45 +++
 backend/tests/test_translation_tenant_assignment_pg.py           |  13 +-
 frontend/api-contract/openapi.json                               |  62 +++-
 frontend/src/locales/en.json                                     |  32 +-
 frontend/src/locales/ja.json                                     |  32 +-
 frontend/src/pages/integrations/AiAccountsPage.test.tsx          |  34 +++
 frontend/src/pages/integrations/AiAccountsPage.tsx               | 207 +++++++------
 frontend/src/pages/super-admin/components/AiJobsSection.test.tsx |  90 +++++-
 frontend/src/pages/super-admin/components/AiJobsSection.tsx      |  83 +++++-
 24 files changed, 1969 insertions(+), 248 deletions(-)
```

## 2. 受入条件（カード §6）

試験のファイル名の略: 新 = `test_openai_translation_pg.py`、鍵 = `test_ai_credentials_pg.py`。

| 基準 | 試験の名前 | 結果 |
|---|---|---|
| A6 store=false・鍵は Authorization だけ | 新 `test_openai_inbound_request_record_and_budget` | 合格 |
| A7 失敗の表の全行 | 新 `test_openai_failures`（21 通り × 和訳と英訳）・`test_openai_unusable_key`・`test_openai_without_key_is_not_ready_and_never_calls`。画面の対応表との突き合わせは `frontend/src/pages/inbox` の試験 | 合格 |
| A15 切り替えの条件・一覧・文脈が残らない | 新 `test_a15_conditions_and_list`（RLS が効く役・接続1本） | 合格 |
| A16 鍵の削除と切り替えの衝突 | 新 `test_a16_delete_waits_for_switch_then_is_refused`・`test_a16_switch_waits_for_delete_then_is_refused` | 合格 |
| A17 指示文のハッシュと JS・Python の一致 | `test_translation_compose.py`（14件）、`secretary-codex/server.test.mjs` の (49)。`sha256sum` で5ファイルが report-c §3 の値と一致 | 合格・一致 |
| A18 画面の文は ja / en の鍵・直書きなし | `npm run check:all`（終了 0。lint は error 0・警告 58）、`AiAccountsPage.test.tsx`・`AiJobsSection.test.tsx` | 合格 |
| A3 openai の鍵で、共通の鍵を使わない | 新 `test_openai_failures`・`test_openai_unusable_key`・`test_openai_wrong_context_raises_and_never_calls` | 合格 |
| A4 openai の行は tenant・費用は空・予算は不変 | 新 `test_openai_inbound_request_record_and_budget`・`test_openai_ignores_budget_stop` | 合格 |
| A8 断られた鍵などは保存しない・20秒で終わる | 新 `test_openai_verify_results`・`test_openai_api_failed_verification_keeps_previous_key`・`test_openai_verify_is_bounded_in_time` | 合格 |
| A9 鍵が応答・ログ・監査ログに出ない | 新 `test_openai_api_register_test_delete`・`test_openai_api_bad_input_is_never_echoed` | 合格 |
| A10 一般の利用者は 403 | 新 `test_openai_api_general_user_is_forbidden` | 合格 |
| unknown の行は全社の失敗の数に残る | 新 `test_unknown_billed_to_stays_in_global_failures` | 合格 |
| 全社の担当は openai にできず選択肢にも出ない | 新 `test_global_cannot_be_openai` | 合格 |
| 行が無い会社: 3行を作る／作らない | 新 `test_a15_conditions_and_list`・`test_rows_are_not_created_when_choice_equals_global` | 合格 |
| `codex_subscription` は会社1・4だけ・会社が無い DB でも失敗しない | `test_openai_choices_migration_pg.py`（B1 の 8件。今回も流した） | 合格 |
| 今ある翻訳・秘書・担当の切り替えの試験 | §3 の表 | 合格（§3 の注） |
| 差分が §2 の範囲だけ | §1 | Opus が判断（§5） |

## 3. 試験の数

裏側は Python 3.12、使い捨ての PostgreSQL 16（localhost）。飛ばした試験は、流した裏側・node・画面のどれも 0。

| 試験 | 合格 | 不合格 | 飛ばし |
|---|---|---|---|
| test_openai_translation_pg.py | 87 | 0 | 0 |
| test_translation_compose.py | 14 | 0 | 0 |
| test_ai_credentials_pg.py | 85 | 0 | 0 |
| test_ai_credentials_tables_pg.py | 5 | 0 | 0 |
| test_openai_choices_migration_pg.py | 8 | 0 | 0 |
| test_translation_tenant_assignment_pg.py | 50 | 0 | 0 |
| test_super_admin_ai_jobs.py | 42 | 0 | 0 |
| test_llm_usage_isolated.py | 14 | 0 | 0 |
| test_secretary_voice_pg.py | 3 | 0 | 0 |
| test_rls_translation_glossary.py・test_rls_secretary_resolve.py | 13 | 0 | 0 |
| test_secretary_dates.py | 538 | 0 | 0 |
| test_secretary_voice.py | 47 | 0 | 0 |
| test_secretary_rules_service_pg.py・tables_pg.py・test_secretary_agent_compose.py | 15 | 0 | 0 |
| test_inbound_translation.py・test_outbound_send_translation.py・test_ticket_channel_translation.py | 21 | 0 | 0 |
| test_translation_glossary.py・monitor.py・task_context.py | 29 | 0 | 0 |
| test_gemini_route.py | 22 | 0 | 0 |
| test_llm_budget.py・test_llm_usage_events_migration_pg.py・test_llm_usage_outcome_filter_pg.py | 41 | 0 | 0 |
| test_tcg_analysis_dashboard_llm_usage.py | 12 | 0 | 0 |
| ops/test_ai_job_assignments_db.py・ops/test_ai_cloud_views.py | 42 | 0 | 0 |
| `node --test secretary-codex/server.test.mjs` | 50 | 0 | 0 |
| 画面 `vitest --project unit`（AiAccountsPage・AiJobsSection・pages/inbox の 23 ファイル） | 181 | 0 | 0 |
| `npx tsc -b` | 通過 | — | — |

注（途中で出た失敗）:

- `psycopg2 InternalError: tuple concurrently updated` が、DB の用意（役を作る移行）で何度か出た。2つの pytest を同時に流した時に2件、ほかにまとめて流した時に各1件。そのファイルだけを流し直すと全部合格した。同時に流していない時の原因は**未確認**。
- `test_rls_*` の2ファイルは、接続先を `postgresql://` で渡すと 13件がエラーになる。CI と同じ `postgresql+asyncpg://` で流して合格した。
- storybook の試験の組は、この作業機にブラウザの版が無く起動できない。unit の組だけを流した。

## 4. 前の審査の指摘5件

| 指摘 | どうしたか |
|---|---|
| (1) 会社の Gemini の鍵で、取引を開いたまま問い合わせる | 直した。全部読む → commit → 呼ぶ → 別の取引で記録 → 会社の文脈を張り直す → 保存。取り直しも取引の外。共通の鍵の道は変えていない。新 `test_company_gemini_calls_outside_transaction`（和訳・英訳 × 成功・失敗） |
| (2) 取り直しだけが失敗すると翻訳全体が失敗する | **変えていない**。設計 §4-2 は「取り直しも同じ鍵」と書くだけで、1回目の訳を使ってよいかは決めていない。共通の鍵の道も、取り直しの呼び出しが失敗すると全体が失敗する（コードを読んだ結果）。1回目を使うかは設計の判断 |
| (3) 確かめの途中で鍵が差し替わると、新しい鍵に確認済みの時刻が付く | 直した。今の鍵が確かめた鍵と同じ時だけ時刻を書く。新 `test_key_replaced_during_test_is_not_marked_verified`（gemini・openai）・`test_same_key_is_marked_verified` |
| (4) `None or "ok"` | `"ok"` に直した |
| (5) OpenAI の 403 の案内が2通り | 登録の時は `model_unavailable`、翻訳の時は `key_rejected`（設計の表のとおり）。翻訳の時の文を「管理者に、鍵の権限の確認と登録し直しを頼んでください」（ja / en）に変えた。登録の時の文は今の「鍵の権限を確かめてください」のまま |

## 5. 設計・カードと違えた所、決めた所

| 所 | 中身 |
|---|---|
| 翻訳の時の 403 の文 | 設計 §4-3 の文に「鍵の権限の確認と」を足した（指摘5） |
| openai の取り直し | しない。容器の道と同じ（取り直しは Gemini の会社だけ） |
| 今ある試験の直し（値の追加） | `USAGE_SDKS` と provider の一覧に `openai-rest`・`openai`。`test_v12` は `20261103_120000`・`20261226_100000` の移行も流す。比べ方は同じ |
| 今ある試験の直し（移行と模擬） | `test_ai_credentials_pg.py` と `test_translation_tenant_assignment_pg.py` の移行の一覧に2本足した。`test_super_admin_ai_jobs.py` は会社の鍵と印を読む所の模擬を足した。`GET /integrations/ai` の期待に `openai` の欄を足した |
| 今ある試験の直し（動きが設計で変わった所） | ① `test_api_only_gemini_in_this_step` を `test_api_only_key_providers` にし、`openai` を外した（口を開いたため。openai の口は新の試験で見る） ② `test_switch_unknown_tenant` の番号を 999 から 424242 に（999 は土台が作る会社で、行が無い会社は切り替えられるようになった） ③ `test_list_and_history_show_company` の期待に会社 999 を足した（動いている会社は全部出す） ④ 同じ試験の選択肢の SELECT に `provider <> 'openai'` ⑤ `AiJobsSection.test.tsx` の切り替えの試験を、選ぶ欄の操作に変えた |
| 画面の口の形 | 会社の行に `uses_global`・`account`（own / shared / none）・`choices`（provider と選べない理由）を足した。`GET /integrations/ai` に `openai` を足した（`source` に `none`） |
| 月額 ChatGPT の会社の「使う鍵・アカウント」 | いつも「共通」。会社のログインは便 D で配線するため |
| 全社の切り替えの判定の順 | openai の選択肢は、「まだ切り替えられない仕事（409）」より先に 422 `choice_mismatch` |
| 切り替えの失敗の文 | 409 の時は理由を出す（`switchRefused`）。使わなくなった鍵 `switchToCodex`・`switchToGemini` は消した |
| `backend/app/services/translation_prompts/` | `__init__.py` と `compose.py` を足した。指示文と答えの形は変えていない。容器の組み立ての許す一覧に無いので、容器には入らない |
| `.github/workflows/`・`server.test.mjs` | 触っていない（表を読む JS の試験は便 C が入れていた） |
| 作業の道具 | 作業用の置き場の試験の台本を、1回だけ `sed -i` で直した（リポジトリのファイルではない） |

## 6. 流した物と、未確認のこと

- `./scripts/dev/executor-preflight.sh` は終了 1（GitHub API に届かない・`gh` の active account が `shingo-cc` でない）。クラウドの都合として続けた。この台本は `git config user.name` を `shingo-cc` にした。
- 1回目の push は提出前の入口（ADR-072 の検査）で止まった。書き方を直して通した。検査は変えていない。
- 変更の途中の試験で、直す前の `test_api_only_gemini_in_this_step[openai]` が作り物の鍵で `api.openai.com` に1回つなごうとし、この作業機の通信の決まりで断られた（外へは届いていない）。
- 裏側の試験の全部（`backend/tests` 全体）は流していない。流したのは §3 の表の物。
- CI は実行していない（PR を作っていない）。
- OpenAI の API の実物は呼んでいない。答えの形（`status`・`output`・`refusal`・`usage`）は作り物の返事で試した。`output_tokens` が考える分を含むことは、公開の資料の検索結果で読んだ（実物では未確認）。このため記録は `candidates_tokens` = 出力 − 考える分。
- 訳の質は測っていない（設計の弊害の表のとおり）。
- 画面は試験と型の確かめだけで、ブラウザでは見ていない。
- 本番・本番DB・通知（作業の対象としての物）・PR 作成・マージには触っていない。本物の鍵とログインは使っていない。

DONE

報告おわり

## 追記: B2 直し（枝 `release/ai-tenant-accounts-b2-fix`）

直し:

1. `backend/app/routers/super_admin_ai_jobs.py` の `put_ai_tenant_translation`: 例外の節を `AiJobNotFound`・`AiChoiceMismatch`・`AiSwitchNotAllowed`・その他の `Exception` に分けた。どの節も rollback → `reset_operator_context` の順（小さな関数 `_discard_switch`）。状態番号と code は同じ。見張りの試験は変えていない。
2. `frontend/src/pages/super-admin/components/AiJobsSection.tsx`: 答えに `choices` が無い時は空の選択肢、`account` が無い時は `aiJobs.none`。新しい文・色・部品は足していない。試験を1つ足した。

試験の結果:

| 試験 | 合格 | 不合格 | 飛ばし |
|---|---|---|---|
| test_no_exception_text_in_http_detail.py・test_super_admin_ai_jobs.py・test_translation_tenant_assignment_pg.py | 93 | 0 | 0 |
| 画面 `vitest --project unit`（AiJobsSection・AiAccountsPage） | 30 | 0 | 0 |
| `npx tsc -b`（`npm run generate:api-types` の後） | 通過 | — | — |
| `npm run check:all` | 終了 0（lint は error 0・警告 58） | — | — |

注:

- 裏側は3ファイルだけを流した。そのため pytest は「カバレッジ 60% 未満」の表示を出した（試験の失敗ではない）。
- `npx tsc -b` は、型ファイルの生成前は `../../api/generated/schema` が無くて失敗した。生成後に通過した。
- CI は実行していない（PR 本文・マージ・本番・DB には触っていない）。
