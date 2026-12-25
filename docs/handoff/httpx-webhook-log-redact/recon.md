# 現在地 — 知らせを送る係の記録に Webhook の鍵が出る件

状態: 調査済み（2026-12-25・Claude Opus）。根拠は origin/main 8d76caa19 と本番の記録の読み取り。

## 0. 既存 ADR の検索

- `git grep -l -i "LogRecordFactory\|webhook.*token.*記録\|記録.*token" -- docs/adr` → docs/adr/ADR-092-deploy-concurrency-control.md・docs/adr/ADR-1039-discord-pdca-agent-console.md・docs/adr/ADR-1095-notice-room-name-sync.md。
- 関係するのは 2 つ。
  - docs/adr/ADR-159-staff-identity-on-discord.md:36: webhook token は暗号化して保存する（便B・送り手 `backend/app/services/discord_webhook_sender.py`）。
  - docs/adr/ADR-1095-notice-room-name-sync.md:22: Webhook の token は記録・例外・戻り値に入れない。
- 記録の伏せ方そのものを決めた ADR は無い。伏せる仕組みは送り手のファイルの中にだけある（§1）。

## 1. 伏せる仕組みは今どこにあるか（観測事実）

- `backend/app/services/discord_webhook_sender.py:37-72` に、httpx・httpcore の記録に出る `/webhooks/<番号>/<鍵>` の鍵を `***` に置き換える仕組みがある（`_install_log_redaction`。記録を作る時点 = LogRecordFactory で置き換える）。
- この仕組みは、`discord_webhook_sender` を import したときにだけ入る（`backend/app/services/discord_webhook_sender.py:72` のモジュール読み込み時の呼び出し）。
- import しているのは次の 6 か所だけ（`git grep -n "discord_webhook_sender" -- backend/app | grep import`）。
  - `backend/app/discord_gateway/ticket_channel_creator.py:34`
  - `backend/app/routers/discord_auto_setup.py:53`
  - `backend/app/routers/discord_ticket_config.py:43`
  - `backend/app/routers/leads.py:2266`・`:2308`・`:2536`
- このため、API とゲートウェイのプロセスでは伏せる仕組みが入る。celery（定期の仕事をする係）では入らない。`backend/app/celery_app.py:9-12` は os と celery だけを読み込む。
- 試験: `backend/tests/test_discord_webhook_sender.py:462-468` が httpx・httpcore とその子の記録で鍵が伏せられることを確かめている。ただし同じ試験のプロセスで送り手を import 済みなので、celery だけのときの抜けは見えない。

## 2. 本番で出ている記録（観測事実）

- 調べ方: Grafana 経由で Loki に問い合わせ。期間 2026-12-23 07:11 JST〜2026-12-25 朝。行そのものは鍵を伏せて書き出した（/private/tmp/claude-501/s/394775796368/scratchpad/k9_webhook_lines.txt）。
- `/api/webhooks/` を含む行は 12 行。そのうち鍵ごと出ている行は 6 行で、すべて celery の `ForkPoolWorker` の httpx の INFO 記録 `HTTP Request: POST https://discord.com/api/webhooks/<番号>/<鍵> "HTTP/1.1 204 No Content"`。
  - 番号の末尾 7074: 12/23・12/24・12/25 の 09:05 JST。`backend/app/celery_app.py:255-258` の毎日 09:05 の会社の分け方の点検（`backend/app/tasks/tenant_isolation_daily_check.py:104` で httpx を使って送る）と時刻が合う。
  - 番号の末尾 3945: 12/23 10:17・10:22・10:52 JST。送り手の仕事はまだ特定していない（未確認）。どの仕事でも celery の中なので、§1 の抜けで説明がつく。
  - 残りの 6 行は、読み取りの照会（AI が流した SQL の文）がデータベースの記録に残ったもの。鍵は入っていない。
- ゲートウェイの記録（`discord_gateway` を含む 163 行）には、Bot の token の形も `/api/webhooks/` も 0 件（ADR-1095 K9 は合格）。
- ほかの鍵の形（httpx の URL の `access_token=`・`key=`・`token=`・`secret=`・Telegram）は 0 件。今回の抜けは Webhook の鍵だけ。

## 3. 記録の置き場と残る期間（観測事実）

- Loki の保存期間は 30 日（`monitoring/loki/loki-config.yaml:29` `retention_period: 30d`）。今ある 6 行は 2027-01-24 ごろまでに消える。
- Loki に入るのは prod1 の docker の記録（`docker-compose.monitoring.yml:226-231` の説明）。prod1 の docker の記録ファイルにも同じ行がある。コンテナを作り直すと消える。

## 4. 未確認

- 番号の末尾 3945 の Webhook を使う仕事の名前。
- 今ある 6 行の鍵を Discord 側で作り直すかどうか（PO の判断。design §6）。
