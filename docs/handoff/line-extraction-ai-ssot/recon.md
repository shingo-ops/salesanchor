# recon — 在庫の解析に使う AI の名前を、担当表の1か所にする

調べた日: 2026-12-29。基準: origin/main 2e0f0aafb（fetch 後、差 0）。

## 1. 求め

- PO（2026-12-29）は、選択肢「在庫の解析もデータベースから読む形にする。使う AI は同じままにします。まず設計を作ってお見せします。」に「1」と答えた。
- 既に承認済みの決まり: docs/adr/ADR-1058-ai-job-assignments.md、docs/handoff/secretary-chatgpt/design.md §4-3・§7 の段1b-2。翻訳の分は済み。残りが解析。

## 2. 今、名前が置かれている所（全件）

探し方: `gemini-[0-9]`・`gpt-[0-9]`・`"sonnet"`・`'sonnet'`・`TRANSLATION_MODEL`・`os.getenv(...MODEL)` を、backend/app/・secretary-agent/・secretary-codex/（試験を除く）で git grep。

| 場所 | 中身 | 扱い |
|---|---|---|
| backend/app/services/gemini_extraction_svc.py:257 | `_GEMINI_MODEL`。解析が使う名前 | 消す |
| backend/app/services/llm_budget.py:89 | `DEFAULT_MODEL`。渡し忘れた時の既定値 | 消す |
| backend/app/services/llm_budget.py:57-85 | 料金表 `LLM_PRICING` のキー | 残す。名前ごとの単価であり、どれを使うかの設定ではない |
| backend/app/services/tenant.py:2051 | 訳文の表の列 `engine` の既定値 | 残す。書き込みは全て値を渡す（backend/app/services/message_translator.py:794,923,977,1127,1169） |

docker-compose.yml・.github/workflows/deploy.yml は 0 件。frontend/src は試験のファイルの見本の値だけで、製品のコードは 0 件。

## 3. `_GEMINI_MODEL` の読み手（全件）

| 場所 | 用途 | 本番で動くか |
|---|---|---|
| backend/app/services/line_analysis_v102_svc.py:457 | 使用記録 | 動く |
| backend/app/services/line_analysis_v102_svc.py:484 | 試行の記録 | 動く |
| backend/app/services/gemini_raw_copy_v8.py:219,223 | 実際の呼び出し | 動く |
| backend/app/services/gemini_extraction_svc.py:391,398 | 旧エンジン v6 | docker-compose.yml:255 の既定は v102 |
| backend/app/services/gemini_extraction_svc.py:484,489 | v7。呼び手は比べ試験の道具だけ | 動かない |
| backend/app/services/tcg_work_comparison_svc.py:100 | 作品名の比べ。製品の呼び手は 0 | 動かない |
| backend/app/tools/prompt_ab.py:39,601 | 比べ試験の道具 | 人が流す時だけ |

使用記録の書き手はほかに2つある（backend/app/services/tcg_extraction_record_svc.py:215-222,254-261）。どちらも `before_send` で受け取った名前（`_requested_model`）を使うので、`before_send` に渡す値を直せば同じ名前になる。

Gemini を呼ぶ所の全件（`generate_content` の検索）は、上の表と翻訳（backend/app/services/message_translator.py:379）と道の切り替え（backend/app/services/gemini_route.py）だけ。

`DEFAULT_MODEL` の読み手は backend/app/services/llm_budget.py の `calculate_cost`・`record_cost` の既定値と `__all__` だけ。製品の呼び手は全て model を渡している（backend/app/services/message_translator.py:876,895,1095）。

## 4. 担当表を読む所

- 読む関数は backend/app/services/ai_assignment.py:41 の `get_ai_assignment`（async）だけ。解析は同期の接続（backend/app/tasks/tcg_extraction.py:97）なので使えない。同期版は無い（同ファイル :3 に「段1b-2 で同じ SQL から足す」）。
- 解析の接続先は `TCG_DB_URL`、無ければ `DATABASE_URL`（backend/app/tasks/tcg_extraction.py:82-95）。担当表には行ごとの閲覧制限が無い。製品のコードで担当表を触るのは backend/app/services/ai_assignment.py だけで、読むか書き換えるかのどちらか（:18・:68・:81・:93・:153・:192・:205・:210）。行を消す処理は無い。アプリの役には読む権限がある（migrations/20261103_120000_create_ai_job_assignments.sql:183）。

## 5. 失敗した時の今の動き

- 試行の行を書く前（`before_send` より前）の失敗では、`recorder.fail` は何も書かない（backend/app/services/tcg_extraction_record_svc.py:115-130,225-）。仕事は pending のまま残る。
- pending のまま 15 分たった仕事は、10 分ごとの回収が流し直す（backend/app/tasks/tcg_extraction_recovery.py:35-36,105-）。
- 指示書の行が無い時も、今この動きになる。担当の行が無い時も同じになる。新しい失敗コードは要らない。

## 6. 画面の「まだ切り替えられません」

- backend/app/services/ai_assignment.py:64 の `SWITCHABLE_JOB_KEYS` は秘書だけ。ほかは 409 `not_wired`（同 :360）。
- 既存設計の段1b-2 は、この止めを消すと書いている。ただし書いたのは 2026-11 で、会社ごとの担当（ADR-1096）より前。
- 今の全社の翻訳の選択肢には、月額の ChatGPT が入っている（本番の選択肢 2782〜2784）。止めを消すと、担当の行が無い会社の翻訳を、全社の設定1つで月額の ChatGPT に変えられる。
- PO の決定は「自社の 001・004 は月額、ほかの会社は自分の OpenAI の鍵」（2026-12-25）。止めを消すとこれに反する操作ができる。
- 解析の選択肢は1つだけ（本番の選択肢 1）。止めを消しても選べる物は今と同じ。

## 7. 本番の基準値（2026-12-29 07:29 JST に読み取りだけで確認）

解析の担当: gemini / gemini-3.1-flash-lite。解析の担当を変えた履歴は 0 件。

| 日（日本時間） | 使用記録 ok | 試行 completed | 試行 failed | AI の種類 |
|---|---|---|---|---|
| 12-21 | 86 | 86 | 0 | 1 |
| 12-22 | 67 | 67 | 1（SOFT_TIME_LIMIT） | 1 |
| 12-23 | 71 | 71 | 0 | 1 |
| 12-24 | 90 | 90 | 0 | 1 |
| 12-25 | 74 | 74 | 0 | 1 |
| 12-26 | 59 | 59 | 0 | 1 |
| 12-27 | 46 | 46 | 0 | 1 |
| 12-28 | 52 | 52 | 0 | 1 |

## 8. 影響を受ける試験

- `_GEMINI_MODEL` を見る: backend/tests/test_gemini_raw_copy_v8.py、backend/tests/test_tcg_work_comparison.py
- 呼び出しを差し替える: test_api_error_auto_retry.py、test_line_analysis_v102_pg.py、test_line_analysis_v102_svc.py、test_reextract_v6_with_v102_pg.py、test_v102_condition_heading.py、test_v102_replay_diff.py（全て backend/tests/）
- 旧エンジン: test_tcg_gemini_extraction.py、test_gemini_error_redact.py、test_tcg_work_id.py、test_pre_extraction_filter.py、test_tcg_extraction_record_pg.py、test_tcg_work_matching_integration.py（全て backend/tests/）
- 道具: backend/tests/test_prompt_ab.py、backend/tests/test_prompt_ab_recompute.py、scripts/accuracy/llm_compare/test_llm_compare.py
- 既定値に頼る: backend/tests/test_llm_budget.py
- 使用記録の一覧と DB の制約の照合は、もうある（backend/tests/test_secretary_voice_pg.py:111-112）。足さない。

## 9. 関連する ADR

`git grep -il line_extraction docs/adr` の結果は ADR-1004 と ADR-1058。ほかに ADR-1062（Gemini の道の切り替え）と ADR-1096（会社ごとの担当）を読んだ。

## 10. 未確認

- 翻訳が担当表から読むようになった後も、止めが翻訳に残された理由。文書に記載が無い。
- 本番の画面の動き。今回は画面を変えないので調べていない。
