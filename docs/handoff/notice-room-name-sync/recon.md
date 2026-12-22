# 現在地の調べ — 知らせの送り先の名前を Discord と両方向でそろえる

版: 第1版 2026-12-23・Claude Opus（設計担当）
基準: origin/main 83ca3a2f7（`git fetch` 後）。行番号はこの版のもの。

## 0. 既存 ADR の検索

- `git grep -il "notification_channels\|知らせの送り先\|webhook" docs/adr/` と `docs/adr/FEATURE-INDEX.md` の Discord・画面の合図の行で探した。
- 関係するもの
  - ADR-091（Bot の担当業務と権限）。部屋の管理は Bot の仕事の内側。
  - ADR-1016（変わった合図の標準）。書き込みの成功で topic を送り、画面が読み直す。
  - ADR-027（画面の文字は t() 経由）／ADR-144（部品の金型）／ADR-067（デザイントークン）。
  - ADR-072（会社ごとのスキーマ。commit のあと reset_tenant_context）。
- 送り先の名前の正本を決めた ADR は無い。今は設計図（`backend/app/discord_blueprints/tenant_1.json`）が知らせの部屋の名前を持ち、DB の名前とは別に持っている。

## 1. Sales Anchor が送り先に送れる知らせ（固定の5種）

- 正本: `backend/app/schemas/notification.py:8-22`（NotificationEventType）。一覧に無い種類は API が受け付けない（同 :11）。

| 種類 | 送り元 |
|---|---|
| lead_assigned | `backend/app/services/lead_assign_notifier.py:64` |
| customer_reply_received | `backend/app/services/customer_reply_notifier.py:46` |
| discord_outside_ticket_post | `backend/app/discord_gateway/outside_ticket_notice.py:175` |
| meta_message_received | `backend/app/routers/webhook.py:1000` |
| tcg_distribution_error | `backend/app/services/tcg_distribution_svc.py:1173` |

## 2. 送り先の表とAPI

- 表: `backend/app/services/tenant.py:1868-1881`（会社ごとのスキーマ）
  - channel_name は varchar(100) NOT NULL、webhook_url は varchar(500) NOT NULL。
  - blueprint_key は部分 UNIQUE。名前に UNIQUE は無い。
  - 部屋の番号（channel_id）の列は無い。
- API: `backend/app/routers/notifications.py`
  - :40-60 入力と出力の形（ChannelCreate / ChannelUpdate / ChannelResponse）。
  - :63-64 `_COLS` / `_UPDATABLE`。
  - :77,84 の読み出しは notifications.view、:93,116 の書き込みは notifications.manage。
  - :92-112 追加、:115-145 変更（`WHERE id=:id AND tenant_id=:tenant_id`、無ければ 404）、:148-159 削除。
  - どれも commit のあとに reset_tenant_context を呼ぶ。
  - Discord には一度も話しかけていない。
- 合図: 書き込みの3本は「今は合図を出さない」表に載っている（`backend/app/realtime/topics.py:297-299`）。画面はほかの人の変更を読み直さない。

## 3. Discord との話し口

- `backend/app/services/discord_rest.py:40-140` の discord_api_request(method, path, bot_token, json, expected_statuses, max_retries)
  - 混んでいる（429）ときは retry_after だけ待つ。5xx は 5〜60 秒待つ。回数を使い切ると DiscordAPIError(status_code)。
  - 失敗の記録には応答の先頭300字を書く。成功の中身は書かない。
- Bot の鍵: API 側は env DISCORD_BOT_TOKEN（`backend/app/routers/discord_own_server.py:246-275`）。ゲートウェイの容器にも同じ env がある（docker-compose.yml の discord-gateway）。
- Discord 公式（Context7 で確認）
  - PATCH /channels/{id} で名前を変える（1〜100字・MANAGE_CHANNELS が要る・CHANNEL_UPDATE が出る）。
  - GET /webhooks/{id} は Bot の鍵で読める。応答に channel_id と guild_id がある。**token も入る**ので、応答の中身を記録に書いてはいけない。
  - CHANNEL_UPDATE は GUILDS の intent に入る。
  - WEBHOOKS_UPDATE は GUILD_WEBHOOKS（1<<5）で届く。特別な許可の要る intent ではない（特別なのは Presences / Members / Message Content の3つだけ）。
  - 回数の上限の具体の数は公式に書かれていない（決め打ちしない）。

## 4. ゲートウェイ（Bot の常駐）

- `backend/app/discord_gateway/client.py`
  - :72-79 intent（guilds あり、webhooks なし）。
  - :98-102 DB の入口。
  - :104-131 サーバーから会社を引く（purpose='customer' だけ）。
  - :156-173 on_ready で別タスクを1回だけ立てる型。
  - :239-269 on_guild_channel_delete の型。
- 名前の変更の出来事（on_guild_channel_update）は受けていない。
- 自社サーバーの一覧: `backend/app/discord_gateway/staff_join.py:79-90`（tenant_discord_config の purpose='own'）。
- 会社のスキーマに入る型: `backend/app/discord_gateway/dm_writer.py:93`（set_tenant_context）。

## 5. 設計図の「確認する／反映する」

- `backend/app/services/discord_blueprint.py`
  - :24-28 知らせの部屋3つ（assign_notice / reply_notice / outside_notice）。
  - :261-273 build_plan の引数（notice_links あり）。
  - :590-658 部屋の照合。discord_id があれば番号で探し、無ければ名前＋親で探す。名前が違えば設計図の名前へ戻す PATCH を出す。
  - :660-687 知らせのつなぎ。
- `backend/app/discord_blueprints/tenant_1.json:40-50` の知らせの部屋3つは discord_id が null。名前（アサイン連絡／返信連絡／部屋の外の書き込み）で探している。
  - **このままアプリで名前を変えると、次の「反映する」で設計図の名前へ戻され、または同じ部屋がもう1つ作られる。**
- `backend/app/routers/discord_own_server.py:278-323` の _read_and_plan。:320 で送り先の表を読む（blueprint_key・event_types・is_active）。

## 6. 画面

- `frontend/src/pages/admin/DiscordWebhookChannelsSection.tsx`（244行）
  - Card＋DataTable＋追加・編集の Modal。
  - :55 で `/notification-channels` を読み、:75 で読み直す。
  - 合図による読み直しは無い。
- 合図を受けて読み直す型
  - `frontend/src/hooks/useRealtimeRefresh.ts`（topics, reload, debounceMs 既定1500）。
  - 使い方の例: `frontend/src/components/NoticeBell.tsx:151`。
  - topic 名の正本: `frontend/src/lib/realtime/topics.ts:2-8`。
  - 試験 `backend/tests/test_realtime_topics.py:131-137` が backend の集合と同じかを照合する。
- PO が選んだ見本: 案1（送り先ごとにカード。名前・URL・知らせの種類がずっと入力欄のまま。カードごとに「削除」「保存」）。

## 7. 本番の今（読むだけの鍵で 2026-12-23 に確認）

- テナント001の送り先は4行。
  - id1: 手で登録。どのサーバーの部屋かは未確認。
  - id2〜4: 設計図の知らせの部屋につないである（blueprint_key あり）。
- id1 と id4 はどちらも discord_outside_ticket_post を受ける（重複。今回は直さない・記録だけ）。

## 8. 観測事実・推測・未確認

- 観測事実: 上の file:line と Context7 の公式資料。
- 推測: なし。
- 未確認
  - Discord の名前変更の回数上限の具体の数（公式に数が無い）。
  - id1 の webhook がどのサーバーの部屋か（実装後の「部屋の状態」の API で分かる）。
