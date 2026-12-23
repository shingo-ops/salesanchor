# 現在地 — 知らせの送り先を変えたときの監査記録に Webhook の鍵が入る件

調べた日: 2026-12-24（JST）。基準: `git fetch` 後の origin/main（3f14ba10a）。

## 1. 既存の ADR（先に検索した結果）

- `git grep -il "audit_log\|監査ログ" docs/adr/` と `docs/adr/FEATURE-INDEX.md:91` を見た。
- `/Users/tanizawashingo/salesanchor/docs/adr/ADR-129-audit-log-coverage-medium.md:21` と `:23`: 監査記録では、鍵にあたる列（`access_token_encrypted`・`raw_token`・`token_hash`）を **除外** すると決まっている。
- `/Users/tanizawashingo/salesanchor/docs/adr/ADR-1095-notice-room-name-sync.md:22` と `:33`: Webhook の token は記録・例外・戻り値に入れない、と決まっている。
- 新しい ADR は要らない。今回の直しは、上の 2 つの決まりにコードを寄せるだけである。

## 2. 観測した事実

### 2-1. 鍵が入る道（1 か所）

- `/Users/tanizawashingo/salesanchor/backend/app/routers/notifications.py:200`: 送り先を変える API（PATCH）は、`webhook_url` が来たかを見る。
- `/Users/tanizawashingo/salesanchor/backend/app/routers/notifications.py:230-233`: `update_data` に `id` と `tenant_id` を足して、そのまま UPDATE に使う。
- `/Users/tanizawashingo/salesanchor/backend/app/routers/notifications.py:242-244`: その `update_data` を、そのまま `record_audit_log(..., new_data=update_data)` に渡している。
- このため、URL を変えたときは `new_data` に Webhook の URL（後ろ半分が鍵）がそのまま入る。
- `/Users/tanizawashingo/salesanchor/backend/app/services/audit.py:305-306`: `record_audit_log` は受け取った dict をそのまま JSON にして保存する。伏せる処理は無い。

### 2-2. 鍵が入らない道（確認済み）

- 作る道 `/Users/tanizawashingo/salesanchor/backend/app/routers/notifications.py:177-179`: `new_data={"channel_name": channel_name}` だけ。URL は入らない。
- 消す道 `/Users/tanizawashingo/salesanchor/backend/app/routers/notifications.py:258-259`: `new_data` を渡していない。
- 送る道 `/Users/tanizawashingo/salesanchor/backend/app/routers/notifications.py:296`: 失敗時に `logger.warning("Discord送信失敗 channel=%d: %s", ch["id"], e)` と例外の文を記録する。httpx 0.28.1（`backend/requirements.txt` と同じ版）で試した。つながらない URL に送った例外の文は `All connection attempts failed`（ConnectError）と空（ConnectTimeout）で、URL の鍵の部分は入らなかった（手元の試し: 架空の URL `.../api/webhooks/111/FAKE-SECRET-PART` で `secret_in_str=False` が 2 回）。

### 2-3. 本番の今の中身（読み取り専用の鍵で数えた・2026-12-24 06:03 JST）

- テナント 001・003・004・005・006 の監査記録で、`new_data`／`old_data` に `/api/webhooks/` を含む行: **すべて 0 行**。
- テナント 001 の `notification_channels` の監査記録は 3 行（作る 1・変える 2）。変える 2 行は 2026-12-24 05:51 の名前の確かめのもので、中身は `id`・`tenant_id`・`channel_name` だけ。
- つまり、本番ではまだ鍵が監査記録に入っていない。URL を画面で付け替えた瞬間から入り始める。
- 2026-12-24 05:58 に Discord 側で名前を変えた件は、監査記録に行が無い（ゲートウェイの道は監査記録を書かない）。これは今回の対象外。

## 3. 試験の現状

- `/Users/tanizawashingo/salesanchor/backend/tests/test_notice_room_sync.py:197-209`: URL だけを変える PATCH の試験がある。監査記録の中身は確かめていない。
- `/Users/tanizawashingo/salesanchor/backend/tests/test_notice_room_sync.py:425`: 記録（ログ）に token が出ないことは確かめているが、監査記録は見ていない。
- 監査記録の差し替えの手本: `/Users/tanizawashingo/salesanchor/backend/tests/test_discord_notice_rooms.py:319` の `audit_mock` と `:416` の `assert "tok-secret" not in json.dumps(...)`。

## 4. 未確認

- 監査記録を画面で見られる人の範囲は、まだ確かめていない（今回の直しはこの範囲によらず必要）。
