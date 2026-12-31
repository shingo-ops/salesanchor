# recon — Facebook・Instagram の接続が3日目に自動で切れる

**仕事名**: meta-token-refresh-fix
**日付**: 2026-12-31
**対象ADR**: ADR-024（関連: ADR-025・ADR-072・ADR-1071・ADR-1095）
**担当**: Opus（設計）

起点: origin/main `3c8d26699`。行番号はこの時点のもの。

## 1. 起きたこと（本番の記録を読み取りだけで確認）

- 会社4の接続は 12/14 23:04 JST にできた。12/15・16・17 の各 03:00 に札の更新が失敗し、12/17 03:00 に自動で切れた。3回とも理由は「環境変数 META_APP_ID が未設定です」。
- 会社6の接続も 11/23 → 11/26 03:00 に同じ理由で切れた。
- 更新に成功した記録（`meta_token_refreshed`）は、全部の会社で0件。
- 切れている間に届いたお客様の文は保存されず、取り戻せない（`public.meta_page_routing` に有効な行が無いと webhook が捨てる）。
- 会社4は 12/31 09:31 JST につなぎ直し済み。同じ動きなら 2027-01-03 03:00 JST にまた切れる（見込み）。

## 2. 原因

| 事実 | 根拠 |
|---|---|
| 夜の更新は celery-worker で動くが、worker に `META_*` が1つも渡っていない | `docker-compose.yml` の celery-worker の environment。backend には `docker-compose.yml:80`・`docker-compose.yml:83` にある。本番の容器でも確認 |
| 値はすでに本番の設定にある | `.github/workflows/deploy.yml:420`・`.github/workflows/deploy.yml:421`。新しい secrets は要らない |
| 番号が無いと、Meta に聞く前に例外になる | `backend/app/services/meta_graph.py:160`・`backend/app/services/meta_graph.py:167` |
| その例外も、通信の失敗も、混雑も、「札が無効」と同じに数えて3回で切る | `backend/app/tasks/refresh_meta_tokens.py` の `_refresh_one_row` と `_count_recent_failures`（理由を見ていない） |
| 切れても誰にも知らせない | 同ファイル。冒頭の説明は「is_active は変更しない」「管理者に再接続を促す」で、動きと違う |
| 毎日 04:30 の接続の点検も、番号が空なので毎回「ずれあり」と誤って記録する | `backend/app/tasks/verify_meta_subscriptions.py:315` |

## 3. 札の性質（Meta の公式文書・Context7 で確認）

- 長期のユーザー札から取った長期のページ札には、期限の日付が無い（facebook-login/guides/access-tokens/get-long-lived）。
- `fb_exchange_token` の説明はユーザー札を替えるもの。ページ札を渡した時に何が返るかは文書に無い。**未確認**。
- `GET /debug_token` は、札が有効か（`is_valid`）、種類（`type`）、期限（`expires_at`）、どのページの物か（`profile_id`）を返す。アプリの番号と秘密の鍵で呼べる。
- 札が無効な時の返事は error code 190。
- 今のコードは返った札を確かめずに上書きする。違う札が返れば、動いている接続を自分で壊す。

## 4. 鍵が記録に残っている（新しく見つけた）

- httpx は送った URL を INFO で記録する。本番の worker に `graph.facebook.com/…?fields=…&access_token=…` の行がある（12/31 に値を伏せて確認）。
- `backend/app/log_redaction.py` が伏せるのは Discord の webhook の URL だけ。
- このまま番号を渡すと、更新の呼び出しの URL に入る `client_secret`・`fb_exchange_token` も記録に残る。先に、または同時に伏せないと渡してはいけない。

## 5. 使える物

- `backend/app/services/meta_graph.py` の `_request`（例外の分け方）と `get_page_subscribed_apps`（札で読むだけの呼び出し。本番の worker で動いた実績あり）。
- 知らせ: `backend/app/services/discord_notifier.py` の `_get_webhook_url`。`ADMIN_NOTIFICATION_DISCORD_WEBHOOK` は worker にある。
- 配線の見張りの形: `backend/tests/test_compose_worker_env.py`（2026-11-04 に Google の予定で同じ漏れがあった時に作った物）。
- worker の Meta を使うほかの係は `backend/app/tasks/avatar.py`。読むのは版の設定だけで、既定は同じ `v19.0`。動きは変わらない。
- 画面 `frontend/src/pages/channels/ChannelsPage.tsx:495` は、期限が空なら出さない。

## 6. 守るファイル

`scripts/guard-files-gate.js` の一覧に、触る予定のファイルは無い。migration・画面・CI 設定・secrets の変更も無い。

## 7. 未確認

- 会社4の札の期限が本番でいくつか。更新が本番で成功するか。どちらも反映後の最初の 03:00 の記録で分かる。
