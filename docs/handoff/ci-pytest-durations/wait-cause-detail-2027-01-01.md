# CI の試験の待ち: どこで待つか・内訳・直しの試し

- 調査日: 2026-12-31 (UTC)。クラウドの使い捨て環境。HEAD 52a06f4a6（origin/main 起点）。
- 前の記録: `origin/release/ci-wait-cause-report` の `wait-cause-2027-01-01.md`。
- python3.12 の venv に `backend/requirements.txt` と `backend/requirements-dev.txt` を入れた。流し始める前のシェルに `CELERY`・`REDIS`・`DATABASE` を含む名前の環境変数は無かった。
- `P` = `pytest -o addopts= -p no:xdist -p no:cacheprovider --no-cov --durations=15 -q`。作業場所は `backend/`。
- 下の出力で `$VENV` は venv の `lib/python3.12/site-packages` を短くしたもの。
- 製品のコード・試験・設定は commit していない。

## 結論

- **待つ呼び出し（file:line）**
  - `backend/app/routers/webhook.py:963` `fetch_avatar_for_lead.delay(`
  - `backend/app/services/inbound_translation.py:21` `translate_inbound_message.delay(`（呼び元 `backend/app/routers/webhook.py:986`）
  - `backend/app/services/tcg_line_import_svc.py:795` `extract_source_message_task.delay(`（呼び元 `:765`）
  - 3 つとも Celery の `.delay()` の中の、Redis の結果置き場への再接続（`celery/backends/redis.py` の `on_task_call` → `consume_from` → `kombu/utils/functional.py` の `retry_over_time`）。
- **19秒と38秒の差の理由: 分かった。** `.delay()` 1 回が約19秒（`Retry (0/20)`〜`(19/20)`、1 秒おき）。19 秒の試験はこれを 1 回、38 秒の試験は 2 回待つ。
  - webhook の 38 秒: `webhook.py:963` と `:986`（(j) で 1 件の中に 2 回の再試行を確認）。
  - line の 38 秒: `tcg_line_import_svc.py:795` を 2 回（(k) で確認）。
- **直しの試し: 効いた。** 同じ 2 ファイル 60 件が、直しなし 382.94s → 直しあり 0.92s（REDIS_URL なし）・0.90s（使い捨て redis あり）。3 回とも 60 passed、終了番号 0。
  - 限り: 流したのはこの 2 ファイルだけ。全体の試験は流していない（未確認）。CI の実機でも流していない（未確認）。
  - 置いた場所は指示の「157行目の直後」ではない（(i) を参照）。

## (e) webhook の 2 件を 1 件ずつ（`-o faulthandler_timeout=8`）

### `::test_existing_lead_does_not_trigger_graph_api`（19.91s、1 passed、exit 0）

Timeout のスタックのうち、`backend/app`・試験の行と celery・kombu・redis の行（全部。socket の行は無かった）。

```
Timeout (0:00:08)!
  File "$VENV/kombu/utils/functional.py", line 349 in retry_over_time
  File "$VENV/celery/backends/redis.py", line 793 in ensure
  File "$VENV/celery/backends/redis.py", line 291 in _reconnect
  File "$VENV/celery/backends/asynchronous.py", line 387 in reconnect_on_error
  File "$VENV/celery/backends/redis.py", line 410 in _consume_from
  File "$VENV/celery/backends/redis.py", line 307 in start
  File "$VENV/celery/backends/redis.py", line 402 in consume_from
  File "$VENV/celery/backends/redis.py", line 782 in on_task_call
  File "$VENV/celery/app/base.py", line 1213 in send_task
  File "$VENV/celery/app/task.py", line 756 in apply_async
  File "$VENV/celery/app/task.py", line 585 in delay
  File "backend/app/services/inbound_translation.py", line 21 in enqueue_inbound_translation
  File "backend/app/routers/webhook.py", line 986 in process_messenger_event
  File "backend/tests/test_webhook_instagram.py", line 1304 in test_existing_lead_does_not_trigger_graph_api
```

1 件だけで流すと待ちは `inbound_translation.py:21` の 1 回（全体で流すと 38 秒になる理由は (j)(l)）。

### `::test_webhook_new_message_calls_customer_reply_notice_once`（0.66s、1 passed、exit 0）

1 件だけで流すと 8 秒を超えず、**Timeout のスタックは出なかった**。ファイル全体では 19.05s かかる（理由は (l)）。

### 追加 (e2): ファイル全体を同じ指定で流し、試験ごとの待ちの行を取った

指示に無い追加。`P -o faulthandler_timeout=8 tests/test_webhook_instagram.py`（38 passed、344.59s、exit 0）。faulthandler は 8 秒の時点の 1 回だけなので、1 件につき最初の待ちだけが出る。以下は `backend/app` と試験の行だけを順に抜いたもの。

```
  File "backend/app/services/inbound_translation.py", line 21 in enqueue_inbound_translation
  File "backend/app/routers/webhook.py", line 986 in process_messenger_event
  File "backend/tests/test_webhook_instagram.py", line 971 in test_process_event_instagram_resolves_parent_page_id
  File "backend/app/routers/webhook.py", line 963 in process_messenger_event
  File "backend/tests/test_webhook_instagram.py", line 1008 in test_process_event_instagram_page_id_null_when_no_mapping
  File "backend/app/routers/webhook.py", line 963 in process_messenger_event
  File "backend/tests/test_webhook_instagram.py", line 1043 in test_process_event_instagram_messaging_persists_record
  File "backend/app/routers/webhook.py", line 963 in process_messenger_event
  File "backend/tests/test_webhook_instagram.py", line 1095 in test_process_event_instagram_changes_format_persists_record
  File "backend/app/routers/webhook.py", line 963 in process_messenger_event
  File "backend/tests/test_webhook_instagram.py", line 1127 in test_process_event_instagram_falls_back_to_page_id
  File "backend/app/routers/webhook.py", line 963 in process_messenger_event
  File "backend/tests/test_webhook_instagram.py", line 1218 in test_new_lead_customer_name_updated_when_graph_api_returns_name
  File "backend/app/routers/webhook.py", line 963 in process_messenger_event
  File "backend/tests/test_webhook_instagram.py", line 1255 in test_new_lead_keeps_default_name_when_graph_api_returns_none
  File "backend/app/routers/webhook.py", line 963 in process_messenger_event
  File "backend/tests/test_webhook_instagram.py", line 1304 in test_existing_lead_does_not_trigger_graph_api
  File "backend/app/routers/webhook.py", line 963 in process_messenger_event
  File "backend/tests/test_webhook_instagram.py", line 1359 in test_long_message_id_persists
  File "backend/app/routers/webhook.py", line 963 in process_messenger_event
  File "backend/tests/test_webhook_instagram.py", line 1412 in test_webhook_new_message_calls_customer_reply_notice_once
  File "backend/app/routers/webhook.py", line 963 in process_messenger_event
  File "backend/tests/test_webhook_instagram.py", line 1432 in test_webhook_duplicate_message_does_not_call_customer_reply_notice
```

## (f) `test_line_source_names.py::test_android_upload_uses_alias_but_preserves_unknown_review_gate`（38.38s、1 passed、exit 0）

```
Timeout (0:00:08)!
  File "$VENV/kombu/utils/functional.py", line 349 in retry_over_time
  File "$VENV/celery/backends/redis.py", line 793 in ensure
  File "$VENV/celery/backends/redis.py", line 291 in _reconnect
  File "$VENV/celery/backends/asynchronous.py", line 387 in reconnect_on_error
  File "$VENV/celery/backends/redis.py", line 410 in _consume_from
  File "$VENV/celery/backends/redis.py", line 307 in start
  File "$VENV/celery/backends/redis.py", line 402 in consume_from
  File "$VENV/celery/backends/redis.py", line 782 in on_task_call
  File "$VENV/celery/app/base.py", line 1213 in send_task
  File "$VENV/celery/app/task.py", line 756 in apply_async
  File "$VENV/celery/app/task.py", line 585 in delay
  File "backend/app/services/tcg_line_import_svc.py", line 795 in _enqueue_extraction
  File "backend/app/services/tcg_line_import_svc.py", line 765 in _import_line_export_impl
  File "backend/app/services/tcg_line_import_svc.py", line 552 in import_line_export
  File "backend/tests/test_line_source_names.py", line 184 in test_android_upload_uses_alias_but_preserves_unknown_review_gate
```

## (g) 名前の引き

`socket.getaddrinfo('redis',6379)` の生の出力（例外の名前、次の行が秒）:

```
socket gaierror [Errno -2] Name or service not known
0.0031325817108154297
```

`/etc/resolv.conf` は `options timeout:2 attempts:3`。名前の引きは約 0.003 秒で失敗するので、19 秒は名前の引きの時間ではなく再試行の間隔の積み重ね（(h)）。

## (h) (e) の 2 件の DEBUG ログ

`P -o log_cli=true --log-cli-level=DEBUG --log-cli-format='%(asctime)s %(name)s %(message)s'`。時刻つきのログ行のうち celery・kombu・redis を含む行（全部。`celery.utils.functional` の行は本文が空）。

### existing_lead（全出力 555 行、celery・kombu・redis を含む行 93、うち時刻つき 34。19.74s、1 passed）

```
17:59:06 celery.utils.functional
17:59:06 celery.utils.functional
17:59:06 celery.utils.functional
17:59:06 celery.utils.functional
17:59:06 celery.utils.functional
17:59:06 celery.utils.functional
17:59:06 celery.utils.functional
17:59:06 celery.utils.functional
17:59:06 celery.utils.functional
17:59:06 celery.utils.functional
17:59:06 celery.utils.functional
17:59:06 kombu.connection No hostname was supplied. Reverting to default 'localhost'
17:59:06 celery.utils.functional
17:59:06 celery.backends.redis Connection to Redis lost: Retry (0/20) now.
17:59:06 celery.backends.redis Connection to Redis lost: Retry (1/20) in 1.00 second.
17:59:07 celery.backends.redis Connection to Redis lost: Retry (2/20) in 1.00 second.
17:59:08 celery.backends.redis Connection to Redis lost: Retry (3/20) in 1.00 second.
17:59:09 celery.backends.redis Connection to Redis lost: Retry (4/20) in 1.00 second.
17:59:10 celery.backends.redis Connection to Redis lost: Retry (5/20) in 1.00 second.
17:59:11 celery.backends.redis Connection to Redis lost: Retry (6/20) in 1.00 second.
17:59:12 celery.backends.redis Connection to Redis lost: Retry (7/20) in 1.00 second.
17:59:13 celery.backends.redis Connection to Redis lost: Retry (8/20) in 1.00 second.
17:59:14 celery.backends.redis Connection to Redis lost: Retry (9/20) in 1.00 second.
17:59:15 celery.backends.redis Connection to Redis lost: Retry (10/20) in 1.00 second.
17:59:16 celery.backends.redis Connection to Redis lost: Retry (11/20) in 1.00 second.
17:59:17 celery.backends.redis Connection to Redis lost: Retry (12/20) in 1.00 second.
17:59:18 celery.backends.redis Connection to Redis lost: Retry (13/20) in 1.00 second.
17:59:19 celery.backends.redis Connection to Redis lost: Retry (14/20) in 1.00 second.
17:59:20 celery.backends.redis Connection to Redis lost: Retry (15/20) in 1.00 second.
17:59:21 celery.backends.redis Connection to Redis lost: Retry (16/20) in 1.00 second.
17:59:22 celery.backends.redis Connection to Redis lost: Retry (17/20) in 1.00 second.
17:59:23 celery.backends.redis Connection to Redis lost: Retry (18/20) in 1.00 second.
17:59:24 celery.backends.redis Connection to Redis lost: Retry (19/20) in 1.00 second.
17:59:25 celery.backends.asynchronous
```

同じ出力の時刻の無い行から: `redis.exceptions.ConnectionError: Error -2 connecting to redis:6379. Name or service not known.`、`Retry limit exceeded while trying to reconnect to the Celery result store backend.`

### new_message（全出力 409 行、celery・kombu・redis を含む行 23、うち時刻つき 12。0.67s、1 passed）

```
17:59:27 celery.utils.functional
17:59:27 celery.utils.functional
17:59:27 celery.utils.functional
17:59:27 celery.utils.functional
17:59:27 celery.utils.functional
17:59:27 celery.utils.functional
17:59:27 celery.utils.functional
17:59:27 celery.utils.functional
17:59:27 celery.utils.functional
17:59:27 celery.utils.functional
17:59:27 celery.utils.functional
17:59:27 kombu.connection No hostname was supplied. Reverting to default 'localhost'
```

`Connection to Redis lost` の行は無い。

## (i) 直しの試し

### 置いた場所（指示と違う）

この HEAD の `backend/tests/conftest.py` の 157 行目の直後は、`INBOX_BADGE_META_MESSAGES_DDL` の SQL の文字列の中だった。そこに足すと Python として実行されず、SQL も壊れる。最初にそこへ入れて `git diff` で確かめ、試験は流さずに `git checkout` で戻した。代わりに、`os.environ` を設定している 20 行目の直後（app の読み込みより前）に置いた。

```
diff --git a/backend/tests/conftest.py b/backend/tests/conftest.py
index 597033963..cf8af2e3f 100644
--- a/backend/tests/conftest.py
+++ b/backend/tests/conftest.py
@@ -18,6 +18,8 @@ import os
 os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
 # data_deletion / celery_app の import-time guard 用に管理者接続も同じ SQLite を使う。
 os.environ.setdefault("ADMIN_DATABASE_URL", os.environ["DATABASE_URL"])
+os.environ.setdefault("CELERY_BROKER_URL", os.environ.get("REDIS_URL") or "memory://")
+os.environ.setdefault("CELERY_RESULT_BACKEND", os.environ.get("REDIS_URL") or "cache+memory://")
 
 # Sprint 2 Reviewer Out-of-scope #1 (PR #510 follow-up) は別 Issue で起票推奨。
 # 本 PR では各テスト側 (test_super_admin_*.py / test_tenant_admin_*.py 等) で
```

### (i0) 直しなし・REDIS_URL なし（60 passed・failed 0・skipped 0、382.94s、exit 0）

```
============================= slowest 15 durations =============================
38.12s call     tests/test_line_source_names.py::test_android_upload_uses_alias_but_preserves_unknown_review_gate
38.09s call     tests/test_webhook_instagram.py::test_long_message_id_persists
38.09s call     tests/test_webhook_instagram.py::test_existing_lead_does_not_trigger_graph_api
38.09s call     tests/test_webhook_instagram.py::test_process_event_instagram_changes_format_persists_record
38.08s call     tests/test_webhook_instagram.py::test_process_event_instagram_page_id_null_when_no_mapping
38.08s call     tests/test_webhook_instagram.py::test_process_event_instagram_falls_back_to_page_id
38.08s call     tests/test_webhook_instagram.py::test_new_lead_customer_name_updated_when_graph_api_returns_name
38.08s call     tests/test_webhook_instagram.py::test_new_lead_keeps_default_name_when_graph_api_returns_none
19.69s call     tests/test_webhook_instagram.py::test_process_event_instagram_resolves_parent_page_id
19.05s call     tests/test_webhook_instagram.py::test_webhook_duplicate_message_does_not_call_customer_reply_notice
19.05s call     tests/test_webhook_instagram.py::test_process_event_instagram_messaging_persists_record
19.05s call     tests/test_webhook_instagram.py::test_webhook_new_message_calls_customer_reply_notice_once
0.74s call     tests/test_webhook_instagram.py::test_process_event_messenger_inbound_persists_record
0.15s call     tests/test_webhook_instagram.py::test_verify_webhook_returns_challenge_when_token_matches
0.01s setup    tests/test_webhook_instagram.py::test_webhook_duplicate_message_does_not_call_customer_reply_notice
60 passed in 382.94s (0:06:22)
```

### (i1) 直しあり・REDIS_URL なし（60 passed・failed 0・skipped 0、0.92s、exit 0）

```
============================= slowest 15 durations =============================
0.12s call     tests/test_webhook_instagram.py::test_process_event_messenger_inbound_persists_record
0.12s call     tests/test_webhook_instagram.py::test_verify_webhook_returns_challenge_when_token_matches
0.05s call     tests/test_line_source_names.py::test_android_upload_uses_alias_but_preserves_unknown_review_gate
0.03s call     tests/test_webhook_instagram.py::test_process_event_instagram_resolves_parent_page_id
0.01s call     tests/test_webhook_instagram.py::test_long_message_id_persists
0.01s call     tests/test_webhook_instagram.py::test_process_event_instagram_page_id_null_when_no_mapping
0.01s call     tests/test_webhook_instagram.py::test_process_event_instagram_falls_back_to_page_id
0.01s call     tests/test_webhook_instagram.py::test_webhook_duplicate_message_does_not_call_customer_reply_notice
0.01s call     tests/test_webhook_instagram.py::test_new_lead_customer_name_updated_when_graph_api_returns_name
0.01s call     tests/test_webhook_instagram.py::test_process_event_instagram_messaging_persists_record
0.01s call     tests/test_webhook_instagram.py::test_webhook_new_message_calls_customer_reply_notice_once
0.01s call     tests/test_webhook_instagram.py::test_existing_lead_does_not_trigger_graph_api
0.01s call     tests/test_webhook_instagram.py::test_new_lead_keeps_default_name_when_graph_api_returns_none
0.01s call     tests/test_webhook_instagram.py::test_process_event_instagram_changes_format_persists_record
0.01s setup    tests/test_webhook_instagram.py::test_long_message_id_persists
60 passed in 0.92s
```

### (i2) 直しあり・`REDIS_URL=redis://localhost:6398/0`（60 passed・failed 0・skipped 0、0.90s、exit 0）

使い捨ての `redis-server`（127.0.0.1:6398、保存なし）を立て、流した後に止めた。

```
============================= slowest 15 durations =============================
0.13s call     tests/test_webhook_instagram.py::test_process_event_messenger_inbound_persists_record
0.12s call     tests/test_webhook_instagram.py::test_verify_webhook_returns_challenge_when_token_matches
0.05s call     tests/test_line_source_names.py::test_android_upload_uses_alias_but_preserves_unknown_review_gate
0.03s call     tests/test_webhook_instagram.py::test_process_event_instagram_resolves_parent_page_id
0.01s call     tests/test_webhook_instagram.py::test_process_event_instagram_page_id_null_when_no_mapping
0.01s call     tests/test_webhook_instagram.py::test_process_event_instagram_messaging_persists_record
0.01s call     tests/test_webhook_instagram.py::test_process_event_instagram_falls_back_to_page_id
0.01s call     tests/test_webhook_instagram.py::test_process_event_instagram_changes_format_persists_record
0.01s call     tests/test_webhook_instagram.py::test_webhook_duplicate_message_does_not_call_customer_reply_notice
0.01s call     tests/test_webhook_instagram.py::test_long_message_id_persists
0.01s call     tests/test_webhook_instagram.py::test_new_lead_keeps_default_name_when_graph_api_returns_none
0.01s call     tests/test_webhook_instagram.py::test_new_lead_customer_name_updated_when_graph_api_returns_name
0.01s call     tests/test_webhook_instagram.py::test_webhook_new_message_calls_customer_reply_notice_once
0.01s call     tests/test_webhook_instagram.py::test_existing_lead_does_not_trigger_graph_api
0.01s setup    tests/test_webhook_instagram.py::test_get_tenant_id_by_page_returns_tenant_when_active_row_exists
60 passed in 0.90s
```

### 戻した後の `git status`（生の出力）

```
On branch release/ci-wait-cause-detail
Your branch is up to date with 'origin/main'.

nothing to commit, working tree clean
```

## (j) 追加: webhook の 38 秒は 2 回の待ち

同じプロセスで `resolves_parent_page_id` → `existing_lead` の順に 2 件流した（`faulthandler_timeout=27` と DEBUG ログ）。2 passed、58.15s（19.74s と 38.16s）。

```
tests/test_webhook_instagram.py::test_process_event_instagram_resolves_parent_page_id
18:14:07 root [Meta] avatar fetch タスク投入失敗（Webhook処理は継続）
18:14:07 celery.backends.redis Connection to Redis lost: Retry (0/20) now.
18:14:25 celery.backends.redis Connection to Redis lost: Retry (19/20) in 1.00 second.
PASSED                                                                   [ 50%]
tests/test_webhook_instagram.py::test_existing_lead_does_not_trigger_graph_api
18:14:26 celery.backends.redis Connection to Redis lost: Retry (0/20) now.
18:14:44 celery.backends.redis Connection to Redis lost: Retry (19/20) in 1.00 second.
18:14:45 root [Meta] avatar fetch タスク投入失敗（Webhook処理は継続）
18:14:45 celery.backends.redis Connection to Redis lost: Retry (0/20) now.
Timeout (0:00:27)!
  File "backend/app/services/inbound_translation.py", line 21 in enqueue_inbound_translation
  File "backend/app/routers/webhook.py", line 986 in process_messenger_event
  File "backend/tests/test_webhook_instagram.py", line 1304 in test_existing_lead_does_not_trigger_graph_api
18:15:03 celery.backends.redis Connection to Redis lost: Retry (19/20) in 1.00 second.
PASSED                                                                   [100%]
38.16s call     tests/test_webhook_instagram.py::test_existing_lead_does_not_trigger_graph_api
19.74s call     tests/test_webhook_instagram.py::test_process_event_instagram_resolves_parent_page_id
============================== 2 passed in 58.15s ==============================
```

`existing_lead` は 18:14:26〜44 の再試行（`webhook.py:963`、後に「avatar fetch タスク投入失敗」）と、18:14:45〜18:15:03 の再試行（27 秒時点のスタックは `webhook.py:986`）の 2 回。

## (k) 追加: line の 38 秒も 2 回の待ち

`faulthandler_timeout=27` と DEBUG ログで 1 件（38.42s、1 passed）。この回だけ、使い捨ての `METADATA_FERNET_KEY` を作って渡した（値は記録しない）。

```
tests/test_line_source_names.py::test_android_upload_uses_alias_but_preserves_unknown_review_gate
18:12:14 celery.backends.redis Connection to Redis lost: Retry (0/20) now.
18:12:32 celery.backends.redis Connection to Redis lost: Retry (19/20) in 1.00 second.
18:12:33 celery.backends.redis Connection to Redis lost: Retry (0/20) now.
Timeout (0:00:27)!
  File "backend/app/services/tcg_line_import_svc.py", line 795 in _enqueue_extraction
  File "backend/app/services/tcg_line_import_svc.py", line 765 in _import_line_export_impl
  File "backend/app/services/tcg_line_import_svc.py", line 552 in import_line_export
  File "backend/tests/test_line_source_names.py", line 184 in test_android_upload_uses_alias_but_preserves_unknown_review_gate
18:12:51 celery.backends.redis Connection to Redis lost: Retry (19/20) in 1.00 second.
PASSED                                                                   [100%]
38.30s call     tests/test_line_source_names.py::test_android_upload_uses_alias_but_preserves_unknown_review_gate
============================== 1 passed in 38.42s ==============================
```

## (l) 追加: 1 件だけだと `webhook.py:963` が待たない理由

`Task.apply_async` を包んで例外を出すだけの一時プラグイン（commit しない）で 1 件ずつ流した生の出力:

existing_lead:

```
TRACE app.tasks.avatar.fetch_avatar_for_lead raised OperationalError: '[Errno 111] Connection refused' cause=ConnectionRefusedError: '[Errno 111] Connection refused' after 0.61s
TRACE app.tasks.translation.translate_inbound_message raised RuntimeError: '\nRetry limit exceeded while trying to reconnect to the Celery result store\nbackend. The Celery application must be restarted.\n' cause=ConnectionError: 'Error -2 connecting to redis:6379. Name or service not known.' after 19.04s
```

new_message:

```
TRACE app.tasks.avatar.fetch_avatar_for_lead raised OperationalError: '[Errno 111] Connection refused' cause=ConnectionRefusedError: '[Errno 111] Connection refused' after 0.61s
```

- `backend/app/tasks/avatar.py` は `shared_task`（54・202・254 行）、`backend/app/tasks/translation.py:16` は `app.celery_app` の `celery_app` を読み込む。
- 推測: プロセスの中でまだ `app.celery_app` が読み込まれていないと、avatar の `.delay()` は Celery の既定のアプリ（ログの `No hostname was supplied. Reverting to default 'localhost'`）に送ろうとして 0.6 秒で断られる。どこかで `app.celery_app` が読み込まれた後は Redis の設定になり 19 秒待つ。
- new_message は `enqueue_inbound_translation` を差し替えている（`test_webhook_instagram.py` の `patch(...)`）ので、待つのは avatar の 1 回だけ。1 件だけならそれも 0.6 秒で終わり、ファイル全体では 19 秒になる。
