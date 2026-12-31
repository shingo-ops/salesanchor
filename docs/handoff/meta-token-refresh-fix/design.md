# Phase 3 設計 — 接続を勝手に切らない・切れる前に知らせる

**対象ADR**: ADR-024
**recon**: docs/handoff/meta-token-refresh-fix/recon.md
**日付**: 2026-12-31
**担当**: Planner・Architect（同じ AI による自己審査）

状態: 設計案作成済み・自己審査 APPROVE（最後の節）。直す3点（番号を渡す・設定漏れでは切らない・知らせる）は PO が 2026-12-31 に指示。本文は PO 未読。

## 1. 目的と範囲

- 目的: つないだ Facebook・Instagram が、こちらの都合で切れない。本当に使えなくなった時は、切れる前にしんごさんが知る。
- 対象: 夜の札の点検と更新、worker への設定の渡し方、記録の伏せ、管理者への知らせ。
- 対象外: 画面、接続の手順、webhook の受け口、切れていた間の文の取り戻し（できない）、すでに残った記録を消すこと。

## 2. 見える変化

| | 変更前 | 変更後 |
|---|---|---|
| つないで3日目 | 必ず切れる | 切れない |
| 設定漏れ・通信の失敗・混雑 | 3回で切れる | 切れない。最初の1回を知らせる |
| 札が本当に無効 | 3晩目に黙って切れる | 1晩目から知らせ、3晩続いたら切って知らせる |
| Meta を呼んだ記録 | 鍵がそのまま残る | 鍵は `***` |

## 3. 変えること

### 3-1. 設定を渡す（`docker-compose.yml`）

celery-worker の environment に `META_APP_ID`・`META_APP_SECRET`・`META_GRAPH_API_VERSION` を backend と同じ書き方で足す。celery-beat には足さない（投げるだけのため）。

### 3-2. 記録の鍵を伏せる（`backend/app/log_redaction.py`）

- 今の入口（`install_webhook_log_redaction`）と同じ場所で、URL の問い合わせ欄のうち `access_token`・`client_secret`・`fb_exchange_token`・`input_token`・`appsecret_proof`・`code` の値を `***` にする。名前が一致する欄だけ。
- 入口の関数名と呼ぶ場所は変えない。webhook の伏せも変えない。

### 3-3. 札を調べる関数（`backend/app/services/meta_graph.py`）

`inspect_token(token)` を足す。`GET /debug_token` を `_request` で呼び、`is_valid`・`type`・`expires_at`・`profile_id` だけの dict を返す。`is_valid` が真偽でない返事は `MetaGraphTransportError`。

### 3-4. 夜の仕事（`backend/app/tasks/refresh_meta_tokens.py`）

選ぶ条件・時刻・会社ごとの回し方は変えない。1件ごとに次の順で進む。

1. 復号する。失敗は記録だけで、切らない（今と同じ）。
2. `inspect_token` で今の札を調べる。
   - 番号や秘密の鍵が無い: 理由 `app_config_missing`。
   - Meta のエラー・混雑: 理由 `meta_api_error`。通信の失敗: 理由 `meta_transport_error`。
   - どれも記録だけで、切らない。
3. `is_valid` が false の時は、`get_page_subscribed_apps` でも確かめる。
   - こちらも error code 190 なら、理由 `token_invalid` で記録する。`token_invalid` だけを数え、3回以上なら切る。
   - 190 以外の結果（成功も含む）なら、理由 `token_check_inconsistent` で記録し、切らない。
4. 有効な時は `expires_at` で分ける。
   - 0（期限なし）: 替えない。DB の期限が空でなければ空にする。
   - 10日より先: 替えない。DB の期限と1日以上違えば合わせる。
   - 数でない: 替えない。DB の期限も変えない。
   - 10日以内: 5 へ。
   - 替えない時は、新しい記録 `meta_token_checked` に種類と期限を残す。
5. `refresh_page_access_token` で新しい札をもらい、保存の前に `inspect_token` で調べる。
   - 有効で、`type` が `PAGE`、`profile_id` が同じページの時だけ、暗号化して保存し `meta_token_refreshed` を残す。期限は調べた値を使う。
   - 違う時は今の札を残し、理由 `new_token_unusable` で記録する。切らない。
   - もらう時・調べる時のエラーは 2 と同じ理由で記録し、切らない。

- 数える関数は、`meta_token_refreshed` と `meta_token_checked` のどちらかが間にあれば、そこで止める。前からある失敗の記録は理由の名前が違うので、切る数に入らない。
- 記録・知らせ・例外の文に、札と鍵の値を書かない。
- 冒頭の説明と `refresh_page_access_token` の説明を、実際の動きに合わせて直す。

### 3-5. 知らせ（`backend/app/services/discord_notifier.py`）

- 管理者用の Discord に、1回の実行で1通まで送る。無ければ送らない。
- 載せるのは次の3つ。
  - 切った接続。
  - 理由が `token_invalid` の接続。
  - 失敗が今夜始まった接続（続いている失敗は毎晩は送らない）と、予期しない例外。
- 会社の名前は `public.tenants` の `tenant_name` から読む（`backend/app/models.py` の `Tenant`）。
- 中身は、会社の名前・ページの名前・起きたこと・次にすること。例: 「〇〇（ページ名）の接続が無効になっています。あと2晩続くと切れます。『連携チャネル』の画面でつなぎ直してください」。画面の呼び名は `frontend/src/locales/ja.json` の実物に合わせる。
- 送れなくても、夜の仕事は失敗にしない。

## 4. DB の決まりとの照合

- 書くのは今ある `tenant_meta_config` の期限・札・有効の印と `audit_logs` だけ。表・列・置き場は増やさない。
- 新しい記録の名前 `meta_token_checked` が `audit_logs.action` の長さと CHECK に合うことを、本物の PostgreSQL の試験で確かめる。
- 切った時の `public.meta_page_routing` への写しは、今ある仕組みのまま。

## 5. 比べて選ばなかった案

| 案 | 選ばない理由 |
|---|---|
| 番号を渡すだけ | 次に設定が漏れた時にまた切れる。返った札を確かめずに上書きする危険も残る |
| 自動で切るのをやめる | 使えない札のまま「接続中」と出続ける。PO の指示は、設定漏れで切らないことと知らせること |
| 毎晩必ず札を替える | 期限の無い札を替える理由が無い。替えるほど壊す機会が増える |
| httpx の記録を全部止める | ほかの調べ物で使っている。鍵の欄だけ伏せれば足りる |

## 外部・過去事例の参照と我々への応用

- 自社 2026-11-04: Google の予定の取り込みが、同じ「worker に設定を渡し忘れ」で毎回何もしなかった（`docker-compose.yml` の celery-worker の注記）。その時の見張りの試験を Meta に広げる。
- 自社 2026-12-24: Discord の webhook の鍵が記録に残っていた件の伏せ（`backend/app/log_redaction.py`）。同じ入口に欄を足す。
- Meta 公式文書（recon §3、2026-12-31 に Context7 で確認）: ページ札の期限と `debug_token` の返り。
- 社外の導入事例は調べていない。合否は下の基準だけで決める。

## 受け入れ基準

| 基準 | 検証方法 |
|---|---|
| K1 worker に3つの設定が渡る。Meta の係が読む名前が足りなければ試験が落ちる | `backend/tests/test_compose_worker_env.py`。`docker-compose.yml` から1行抜くと落ちることも見る |
| K2 設定漏れ・通信の失敗・混雑・190 以外のエラーが3回以上続いても切れない | `backend/tests/test_refresh_meta_tokens.py`。理由ごとに1件 |
| K3 札が無効で確かめも190の時だけ、3晩目に切れる。2晩目までは切れない | 本物の PostgreSQL の試験。`tenant_meta_config`・`audit_logs`・`public.meta_page_routing` の3つを読む |
| K4 前からある失敗の記録が3件あっても、新しい `token_invalid` 1件では切れない | 同じ試験 |
| K5 期限なしの札は替えない。`refresh_page_access_token` の呼び出し0回 | `backend/tests/test_refresh_meta_tokens.py` |
| K6 違うページ・違う種類・無効の札が返ったら、今の札が1バイトも変わらない | 同上。3件 |
| K7 知らせは1回の実行で1通まで。続いている失敗では送らない。文に札と鍵が無い | 同上 |
| K8 記録の URL に鍵の値が残らない。鍵でない欄はそのまま | `backend/tests/test_log_redaction.py` |
| K9 本番: 反映後の最初の 03:00 に、会社4の接続の記録が `meta_token_checked` か `meta_token_refreshed`。接続は有効のまま | 本番の読み取り |
| K10 本番: 同じ日の 04:30 の点検で、番号が空のための「ずれあり」が出ない | 本番の読み取り |
| K11 本番: 2027-01-03 03:00 JST を過ぎても会社4の接続が有効 | 本番の読み取り |
| K12 本番: 反映後の worker の記録で、Meta の URL の鍵が `***` | 値を伏せて読む |
| K13 知らせに本物の会社の名前が出る。無い列を読んで番号だけになることがない | 本物の PostgreSQL の試験 `backend/tests/test_refresh_meta_tokens_pg.py` |

## 維持の仕組み

守り手: backend/tests/test_compose_worker_env.py

設定の渡し忘れは上の試験が PR で止める。夜の仕事の失敗は、管理者用の Discord への知らせで分かる。

## 戻し方

PR を取り消して反映する。DB の形は変わらないので、戻す作業は無い。戻すと3日で切れる動きも戻るため、戻した日に接続を確かめる。

## 残ること

- すでに残っている記録の中の札: 記録を読めるのは管理者だけ。どう扱うかは PO に聞く。
- 会社6の接続は切れたまま。つなぎ直しは PO だけができる。

## 自己審査（Architect）

- 判定: **APPROVE**（2026-12-31）。同じ AI による審査で、独立した第二者の審査ではない。
- `debug_token` の返りの `profile_id` は、公式の例ではシステムユーザーの札でだけ確認した。ページ札で返らない場合は K6 の道で「替えない・切らない」側に倒れる。期限なしの札なら替える道に入らない。
- 札を2つの方法で確かめてから切るので、番号と秘密の鍵の組が間違っているだけでは切れない。
