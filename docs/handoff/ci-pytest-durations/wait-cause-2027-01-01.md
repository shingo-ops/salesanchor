# CI を台に分けると test_webhook_instagram.py が待つ原因の調べ

- 調査日: 2026-12-31 (UTC)。クラウドの使い捨て環境。HEAD c4e02474a（origin/main 起点）。
- Python 3.12.3 / pytest 8.3.5 / celery 5.7.0 / kombu 5.7.0 / redis(py) 8.2.1。
- 製品のコード・試験・設定は変えていない。

## 前提（流し方）

- venv には `backend/requirements.txt` と `backend/requirements-dev.txt` の両方を入れた（CI と同じ組み合わせ: `.github/workflows/test.yml:172`）。
- 流す前のシェルに `CELERY_*`・`REDIS_URL`・`DATABASE_URL` の名前の環境変数は無かった。
- `getent hosts redis` は終了番号 2（`redis` という名前は引けない）。
- 指定の形 `pytest -p no:xdist -p no:cacheprovider --no-cov --durations=15 -q` はそのままでは動かなかった（`backend/pyproject.toml:65` の `addopts` に `-n auto` があるため）。生の出力:

```
ERROR: usage: pytest [options] [file_or_dir] [file_or_dir] [...]
pytest: error: unrecognized arguments: -n --dist=loadfile tests/test_webhook_instagram.py
  inifile: /root/worktrees/salesanchor/release-ci-wait-cause-report/backend/pyproject.toml
  rootdir: /root/worktrees/salesanchor/release-ci-wait-cause-report/backend

exit 4
```

- そのため下の全部で `-o addopts=` を足した。以下 `P` = `pytest -o addopts= -p no:xdist -p no:cacheprovider --no-cov --durations=15 -q`。

## (a) `P tests/test_webhook_instagram.py`

```
============================= slowest 15 durations =============================
38.14s call     tests/test_webhook_instagram.py::test_process_event_instagram_falls_back_to_page_id
38.12s call     tests/test_webhook_instagram.py::test_process_event_instagram_page_id_null_when_no_mapping
38.11s call     tests/test_webhook_instagram.py::test_process_event_instagram_changes_format_persists_record
38.11s call     tests/test_webhook_instagram.py::test_new_lead_customer_name_updated_when_graph_api_returns_name
38.11s call     tests/test_webhook_instagram.py::test_long_message_id_persists
38.10s call     tests/test_webhook_instagram.py::test_new_lead_keeps_default_name_when_graph_api_returns_none
38.10s call     tests/test_webhook_instagram.py::test_existing_lead_does_not_trigger_graph_api
19.80s call     tests/test_webhook_instagram.py::test_process_event_instagram_resolves_parent_page_id
19.07s call     tests/test_webhook_instagram.py::test_webhook_duplicate_message_does_not_call_customer_reply_notice
19.07s call     tests/test_webhook_instagram.py::test_process_event_instagram_messaging_persists_record
19.06s call     tests/test_webhook_instagram.py::test_webhook_new_message_calls_customer_reply_notice_once
0.84s call     tests/test_webhook_instagram.py::test_process_event_messenger_inbound_persists_record
0.52s call     tests/test_webhook_instagram.py::test_verify_webhook_returns_challenge_when_token_matches
0.08s setup    tests/test_webhook_instagram.py::test_process_event_messenger_inbound_persists_record
0.02s setup    tests/test_webhook_instagram.py::test_verify_webhook_returns_challenge_when_token_matches
38 passed in 345.79s (0:05:45)
exit 0
```

## (b) `CELERY_BROKER_URL=memory:// CELERY_RESULT_BACKEND=cache+memory:// P tests/test_webhook_instagram.py`

```
============================= slowest 15 durations =============================
0.24s call     tests/test_webhook_instagram.py::test_verify_webhook_returns_challenge_when_token_matches
0.21s call     tests/test_webhook_instagram.py::test_process_event_messenger_inbound_persists_record
0.04s call     tests/test_webhook_instagram.py::test_process_event_instagram_resolves_parent_page_id
0.02s call     tests/test_webhook_instagram.py::test_process_event_instagram_page_id_null_when_no_mapping
0.02s call     tests/test_webhook_instagram.py::test_process_event_instagram_falls_back_to_page_id
0.02s call     tests/test_webhook_instagram.py::test_process_event_instagram_messaging_persists_record
0.02s call     tests/test_webhook_instagram.py::test_webhook_duplicate_message_does_not_call_customer_reply_notice
0.02s call     tests/test_webhook_instagram.py::test_new_lead_customer_name_updated_when_graph_api_returns_name
0.02s call     tests/test_webhook_instagram.py::test_long_message_id_persists
0.02s call     tests/test_webhook_instagram.py::test_process_event_instagram_changes_format_persists_record
0.02s call     tests/test_webhook_instagram.py::test_new_lead_keeps_default_name_when_graph_api_returns_none
0.02s setup    tests/test_webhook_instagram.py::test_verify_webhook_returns_challenge_when_token_matches
0.01s call     tests/test_webhook_instagram.py::test_webhook_new_message_calls_customer_reply_notice_once
0.01s call     tests/test_webhook_instagram.py::test_existing_lead_does_not_trigger_graph_api
0.01s setup    tests/test_webhook_instagram.py::test_get_tenant_id_by_ig_account_returns_none_when_inactive
38 passed in 1.16s
exit 0
```

## (c) `P tests/test_real_redis_lockout.py tests/test_webhook_instagram.py`（REDIS_URL なし）

lockout の 3 件は skip（`test_real_redis_lockout.py` が指す Redis を立てていない）。待ちは消えなかった。

```
============================= slowest 15 durations =============================
38.09s call     tests/test_webhook_instagram.py::test_process_event_instagram_resolves_parent_page_id
38.07s call     tests/test_webhook_instagram.py::test_process_event_instagram_page_id_null_when_no_mapping
38.07s call     tests/test_webhook_instagram.py::test_process_event_instagram_changes_format_persists_record
38.07s call     tests/test_webhook_instagram.py::test_long_message_id_persists
38.07s call     tests/test_webhook_instagram.py::test_process_event_instagram_falls_back_to_page_id
38.06s call     tests/test_webhook_instagram.py::test_new_lead_customer_name_updated_when_graph_api_returns_name
38.06s call     tests/test_webhook_instagram.py::test_new_lead_keeps_default_name_when_graph_api_returns_none
38.06s call     tests/test_webhook_instagram.py::test_existing_lead_does_not_trigger_graph_api
19.18s call     tests/test_webhook_instagram.py::test_process_event_messenger_inbound_persists_record
19.05s call     tests/test_webhook_instagram.py::test_process_event_instagram_messaging_persists_record
19.04s call     tests/test_webhook_instagram.py::test_webhook_duplicate_message_does_not_call_customer_reply_notice
19.04s call     tests/test_webhook_instagram.py::test_webhook_new_message_calls_customer_reply_notice_once
0.23s call     tests/test_webhook_instagram.py::test_verify_webhook_returns_challenge_when_token_matches
0.01s setup    tests/test_webhook_instagram.py::test_get_tenant_id_by_page_ignores_inactive_row
0.01s setup    tests/test_real_redis_lockout.py::TestRealRedisLockout::test_s1_cached_user_bypasses_ip_lock
38 passed, 3 skipped in 381.78s (0:06:21)
exit 0
```

### 追加 (c2): CI と同じく REDIS_URL を渡し、到達できる Redis がある形

指示の (a)〜(d) に無い追加。クラウド内に使い捨ての `redis-server`（localhost:6398、保存なし、調べた後に停止）を立てた。
`REDIS_URL=redis://localhost:6398/0 P tests/test_real_redis_lockout.py tests/test_webhook_instagram.py`

```
============================= slowest 15 durations =============================
6.49s call     tests/test_real_redis_lockout.py::TestRealRedisLockout::test_s1_cached_user_bypasses_ip_lock
0.06s call     tests/test_webhook_instagram.py::test_process_event_messenger_inbound_persists_record
0.02s setup    tests/test_real_redis_lockout.py::TestRealRedisLockout::test_s1_cached_user_bypasses_ip_lock
0.02s call     tests/test_webhook_instagram.py::test_process_event_instagram_resolves_parent_page_id
0.02s call     tests/test_webhook_instagram.py::test_process_event_instagram_page_id_null_when_no_mapping
0.02s call     tests/test_webhook_instagram.py::test_process_event_instagram_messaging_persists_record
0.02s call     tests/test_webhook_instagram.py::test_new_lead_customer_name_updated_when_graph_api_returns_name
0.02s call     tests/test_webhook_instagram.py::test_process_event_instagram_falls_back_to_page_id
0.02s call     tests/test_webhook_instagram.py::test_long_message_id_persists
0.02s call     tests/test_webhook_instagram.py::test_webhook_duplicate_message_does_not_call_customer_reply_notice
0.01s call     tests/test_webhook_instagram.py::test_process_event_instagram_changes_format_persists_record
0.01s call     tests/test_webhook_instagram.py::test_webhook_new_message_calls_customer_reply_notice_once
0.01s call     tests/test_webhook_instagram.py::test_new_lead_keeps_default_name_when_graph_api_returns_none
0.01s call     tests/test_webhook_instagram.py::test_existing_lead_does_not_trigger_graph_api
0.01s setup    tests/test_webhook_instagram.py::test_persist_meta_message_creates_lead_for_messenger
41 passed, 1 warning in 7.29s
exit 0
```

### 追加 (a2): 同じ Redis があり、lockout のファイルが無い形

`REDIS_URL=redis://localhost:6398/0 P tests/test_webhook_instagram.py`

```
============================= slowest 15 durations =============================
38.12s call     tests/test_webhook_instagram.py::test_process_event_instagram_page_id_null_when_no_mapping
38.11s call     tests/test_webhook_instagram.py::test_process_event_instagram_falls_back_to_page_id
38.11s call     tests/test_webhook_instagram.py::test_process_event_instagram_changes_format_persists_record
38.10s call     tests/test_webhook_instagram.py::test_new_lead_customer_name_updated_when_graph_api_returns_name
38.10s call     tests/test_webhook_instagram.py::test_new_lead_keeps_default_name_when_graph_api_returns_none
38.10s call     tests/test_webhook_instagram.py::test_long_message_id_persists
38.10s call     tests/test_webhook_instagram.py::test_existing_lead_does_not_trigger_graph_api
19.71s call     tests/test_webhook_instagram.py::test_process_event_instagram_resolves_parent_page_id
19.06s call     tests/test_webhook_instagram.py::test_process_event_instagram_messaging_persists_record
19.06s call     tests/test_webhook_instagram.py::test_webhook_duplicate_message_does_not_call_customer_reply_notice
19.05s call     tests/test_webhook_instagram.py::test_webhook_new_message_calls_customer_reply_notice_once
0.67s call     tests/test_webhook_instagram.py::test_process_event_messenger_inbound_persists_record
0.13s call     tests/test_webhook_instagram.py::test_verify_webhook_returns_challenge_when_token_matches
0.07s setup    tests/test_webhook_instagram.py::test_process_event_messenger_echo_skips_translation_enqueue
0.01s setup    tests/test_webhook_instagram.py::test_process_event_instagram_changes_format_persists_record
38 passed in 344.95s (0:05:44)
exit 0
```

## (d) celery が broker_url を返す所（venv の `celery/app/utils.py`）

`grep -n "broker_url\|BROKER_URL" app/utils.py`

```
99:            self.broker_url
107:            self.broker_url
111:    def broker_url(self):
113:            os.environ.get('CELERY_BROKER_URL') or
114:            self.first('broker_url', 'broker_host')
480:            elif key.lower() in ('broker_url', 'broker_read_url', 'broker_write_url'):
```

- `celery/app/utils.py:113` — `broker_url` は参照のたびに環境変数 `CELERY_BROKER_URL` を先に読む。
- `celery/app/utils.py:120` — `result_backend` も同じく `CELERY_RESULT_BACKEND` を先に読む。
- このため、`app/celery_app.py` が読み込まれた後で環境変数が設定されても、設定値が使われうる（コードを読んだ範囲。読み込み順を変えた実測はしていない）。

## 仮説: 合う

対象の仮説: 「`test_real_redis_lockout.py` が同じ台に無いと、既定の `redis://redis:6379/1` のまま `.delay()` が名前の引けない相手を待つ」。

根拠:

- (a) と (b): broker と結果の置き場を memory にするだけで 345.79s → 1.16s。待ちは Celery の接続先で決まる。
- (c2) と (a2): 違いは lockout のファイルの有無だけで、7.29s と 344.95s。
- `backend/tests/test_real_redis_lockout.py:43-44` が読み込み時に `os.environ.setdefault` で 2 つの変数を `REDIS_URL` の値にして、戻さない。
- `backend/app/celery_app.py:19` の既定は `redis://redis:6379/1`、`:20` は `redis://redis:6379/2`。
- `.github/workflows/test.yml` の pytest の段は `REDIS_URL: redis://localhost:6379/0` を渡している。

補足と限り:

- (c) の結果から、lockout のファイルがあるだけでは足りない。そのファイルが指す先に Redis が居ることも必要。(c) では指す先に何も立てておらず、待ちは残った。つまり待ちは「名前が引けない」場合に限らず、接続できない相手でも出る。
- 未確認: CI の実機でこの通りになっていること（クラウドでの再現のみ）。
- 未確認: 待っている呼び出しがどれか（スタックは取っていない）。`app/routers/webhook.py:963` に `fetch_avatar_for_lead.delay(` があることは grep で見たが、12 件すべてがここで待つかは確かめていない。
- 未確認: 19 秒と 38 秒の内訳（再試行の回数など）。

## 直し方の案（実際には直していない）

1. 推す案: `backend/tests/conftest.py` の先頭で、試験の間の既定を `CELERY_BROKER_URL=memory://`・`CELERY_RESULT_BACKEND=cache+memory://` にする（`os.environ.setdefault`）。どの台に分けても同じ条件になる。(b) で 38 件が通ることを確認。全体の試験をこの設定で流すことは未実施。
2. 合わせて: `test_real_redis_lockout.py:43-44` の `setdefault` を無くすか、試験の間だけにして戻す。ほかの試験がファイルの組み合わせに左右されなくなる。ただし案 1 なしでこれだけ行うと、1 台で全部流しても待つようになる（推測）。
3. 別の案: `.github/workflows/test.yml` の env に 2 つの変数を足す。CI だけに効き、手元やクラウドの待ちは残る。
