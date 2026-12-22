# 設計 — 知らせの送り先の名前とWebhookを会社ごとに変え、Discordと両方向ですぐそろえる

版: 第1版 2026-12-23・Claude Opus（設計担当）
根拠: docs/handoff/notice-room-name-sync/recon.md（以下 recon）
記録: docs/adr/ADR-1095-notice-room-name-sync.md

PO の決定（原文は docs/specs/discord-server-management/ideal-state.md の 2026-12-23 節）
- R1〜R4: 名前は会社ごとに自由に変えられる／Webhook も変えられる／アプリで変えたら Discord の部屋の名前も変わる／即時。
- 「1」: Discord で変えた名前も、すぐアプリに反映する。
- 「1」: 成功の基準 K1〜K7 を承認。あわせて「リロードしなくても自動でアプリ側にも反映される仕組みは実現できるか？」と質問（→ K8 として本設計に入れる）。
- 画面は案1（送り先ごとのカード・入力欄はずっと開いたまま）。

## 1. 目的

- 知らせの部屋の名前を、アプリの1か所で決められるようにする。アプリと Discord の名前がずれない状態にする。
- 画面を開いたままでも、ほかの人や Discord 側の変更がすぐ見えるようにする。

## 2. 対象と対象外

- 対象
  - 送り先 API（`backend/app/routers/notifications.py`）
  - 新しい共通の部品（`backend/app/services/notice_room_sync.py`）
  - 合図の表（`backend/app/realtime/topics.py`、`frontend/src/lib/realtime/topics.ts`）
  - ゲートウェイ（`backend/app/discord_gateway/client.py`）
  - 設計図の照合（`backend/app/services/discord_blueprint.py`、`backend/app/routers/discord_own_server.py`）
  - 画面（`frontend/src/pages/admin/DiscordWebhookChannelsSection.tsx`、`frontend/src/locales/ja.json`・`frontend/src/locales/en.json`）
  - 試験
- 対象外
  - 表の形（列の追加・migration は無し）
  - 知らせを送る5か所の送り元
  - 顧客用サーバーの自動作成
  - 運営者あての知らせ
  - id1 と id4 の重複（記録だけ）
  - スマホ幅の専用の画面
  - 権限（notifications.view / manage のまま）

## 3. 決めたこと（変更前と変更後）

### 3-1. 名前の正本と部屋の見つけ方

- 変更前
  - 名前は DB と設計図の2か所にある（recon §5）。
  - 部屋の番号はどこにも持っていない。
- 変更後
  - 名前の正本は `notification_channels.channel_name` の1か所にする。値は常に「Discord が返した名前」と同じにする。
  - 部屋は保存しない。毎回 Webhook から引く。
    1. URL から webhook の番号を取り出す（`discord.com` / `discordapp.com` / `canary.` / `ptb.`、`/api/` と `/api/v数字/` の両方）。
    2. GET /webhooks/{番号}（Bot の鍵）で channel_id と guild_id を得る。
    3. GET /channels/{channel_id} で今の名前を得る。
  - 列を足さないので、正本は増えない（DB の SSOT）。
- 部屋をそろえられる条件（以下「つながっている」）: Webhook が引けて、その guild_id が、その会社の `public.tenant_discord_config` に登録されたサーバー（purpose は問わない・guild_id が空でない）のどれかであること。
- つながっていない送り先は名前の欄を変えられない（K5）。理由は次の3つ。
  - `webhook_unresolvable`: Webhook が引けない（消された・形が違う）
  - `not_in_registered_server`: 登録していないサーバーの部屋
  - `discord_unreachable`: Discord に届かない

### 3-2. 新しい共通の部品 `backend/app/services/notice_room_sync.py`

API とゲートウェイの両方がこれだけを使う。実装を2つにしない。

- `parse_webhook_id(url) -> str | None`
- `async resolve_room(webhook_url, bot_token) -> RoomInfo(channel_id, guild_id, name)`
  - discord_rest.discord_api_request を max_retries=1 で使う。画面の保存が分単位で待たないようにするため。
  - 引けないときは理由つきの例外（RoomUnresolved(reason)）を出す。
  - **応答の中身（token を含む）を記録・例外の文・戻り値に入れない。** 戻すのは3つの値だけ。
- `async registered_guild_ids(db, tenant_id) -> set[str]`
- `async room_status(db, tenant_id, rows, bot_token) -> list[{id, syncable, reason}]`
- `async rename_room(channel_id, new_name, bot_token) -> str`
  - PATCH /channels/{id} {"name": new_name} を max_retries=1 で送る。
  - **Discord が返した名前**を戻す（Discord が形を整えることがあるため）。
- `async resync_tenant(db_factory, tenant_id, bot_token) -> int`
  - 会社のスキーマに入る（dm_writer.py:93 の set_tenant_context の型）。
  - 全行の Webhook を引く。DB の名前と Discord の名前が違う行だけ、Discord の名前で UPDATE する。
  - commit のあと reset_tenant_context を呼ぶ。
  - 1行でも変えたら publish_change("notification.channels", SCOPE_TENANT, tenant_id) を1回送る。
  - 変えた行の数を戻す。引けない行は記録して飛ばす（token を書かない）。

### 3-3. API の動き（`backend/app/routers/notifications.py`）

- 変更（PATCH）で、名前か URL が変わるとき:
  1. 行を読む（無ければ今の 404）。
  2. 新しい URL（URL を変えないなら今の URL）から部屋を引く。
     - 新しい URL が引けない → 422 `webhook_unresolvable`。
     - 名前を変えたいのに、つながっていない → 409 `room_locked:<理由>`。
  3. 名前が Discord の名前と違えば、rename_room を呼ぶ。Discord の答えごとの返し方:

     | Discord の答え | API の答え |
     |---|---|
     | 429 | 429 `discord_rate_limited` |
     | 400 | 422 `discord_rejected_name` |
     | 403 | 409 `bot_no_permission` |
     | そのほか | 502 `discord_unreachable` |

  4. DB に入れる名前は Discord が返した名前。URL だけを変えたときは、新しい部屋の今の名前を入れる（K3）。
  5. Discord が断ったときは DB を変えない（K7）。名前を変えたあとに DB への書き込みが失敗した場合は、ゲートウェイの出来事で Discord の名前に戻る（自己修復）。
- event_types と is_active だけを変えるときは Discord に話しかけない（今のまま）。
- 追加（POST）
  - Webhook が引けて、つながっていれば、入力した名前で Discord の部屋の名前を変え、Discord が返した名前を入れる。
  - つながっていなければ、入力した名前をそのまま入れる（今の動き）。
- 削除（DELETE）: Discord に話しかけない。
- 新しい読み出し `GET /api/v1/notification-channels/room-status`（notifications.view）
  - 戻り値は `[{id, syncable, reason}]`。
  - Discord に届かないときも 200 で、各行を reason=discord_unreachable にする（画面を落とさない）。
  - ルートの定義順は `/{channel_id}` の付くルートより前にする。
- Bot の鍵は今の自社サーバーの画面と同じ env DISCORD_BOT_TOKEN。空なら全行 `discord_unreachable`、変更は 502。

### 3-4. 合図（ADR-1016）

- 3本の書き込みルートを NO_SIGNAL_ROUTES（topics.py:297-299）から外し、WRITE_ROUTE_TOPICS に `TOPIC_NOTIFICATION_CHANNELS = "notification.channels"`・SCOPE_TENANT で載せる。成功の後に中間の層が合図を送る（今の仕組み）。
- ゲートウェイが送るので、TENANT_TASK_TOPICS にも同じ topic を載せる（calendar.events の先例 topics.py:44-46）。
- `frontend/src/lib/realtime/topics.ts` に `notificationChannels: "notification.channels"` を足す（試験 test_realtime_topics.py:131-137 が照合）。

### 3-5. ゲートウェイ（Discord → アプリ）

- `on_guild_channel_update(before, after)`
  - before.name と after.name が違うときだけ動く。
  - サーバーの番号から会社を引き（tenant_discord_config・purpose は問わない）、各会社に resync_tenant を呼ぶ。
- intent に `webhooks = True` を足し、`on_webhooks_update(channel)` でも同じことをする（Discord で Webhook を付け替えたとき）。特別な許可の要る intent ではない（recon §3）。
- on_ready で resync を1回だけ走らせる（止まっていた間の変更を拾う）。今の「1回だけ立てる」型（client.py:156-173）に合わせ、close で止める。
- 出来事の処理の失敗は警告の記録だけにする。ゲートウェイを落とさない。
- 行き来の繰り返しは起きない。名前が同じなら UPDATE も PATCH もしないため。

### 3-6. 設計図の「確認する／反映する」（K4）

- `_read_and_plan`（discord_own_server.py:278-323）の送り先の読み出しに id・channel_name・webhook_url を足す。
- blueprint_key が NOTICE_ROOMS の行は resolve_room で部屋を引く。`notice_rooms: dict[key, {"channel_id","name"} | None]` を build_plan に渡す。
- build_plan の部屋の照合（discord_blueprint.py:590-658）で、key が notice_rooms にあるとき:
  - 値が None（引けない）→ 問題 `notice_room_unresolved` を出す。作らない・名前を戻さない。
  - 値がある → `ch = ch.model_copy(update={"discord_id": 番号, "name": 名前})` にしてから今の照合を通す。
- その結果、名前を戻す PATCH も、同じ部屋の作り直しも出ない。notice_rooms が None（引数なし）のときは今と同じ結果にする（今の試験を壊さない）。

### 3-7. 画面（案1）

- `frontend/src/pages/admin/DiscordWebhookChannelsSection.tsx` の DataTable と編集の Modal をやめる。送り先1件ごとに入力欄の開いたカードにする。
- カードの中身（見本 project/Main.dc.html の順）
  - 名前の入力
  - 状態（有効／無効）
  - Webhook URL の入力（全文が見える）
  - 知らせの種類のチェック
  - 「削除」「保存」
- 部品は今ある金型だけを使う: Card、TextFieldControl、Checkbox、Button、Badge（または今の badge の class）、Spinner、LoadingBlock。
  - 色・寸法の直書きは無し。必要な並べ方は `discord-config.css` に、既存のトークンの変数だけで書く。
  - 新しい部品は作らない。
- つながっていないカードは名前の欄を読むだけにし、理由の文を出す（reason ごとに t() のキー）。
- 保存は1枚ずつ（PATCH）。保存中はそのカードのボタンを止める。
- 失敗は reason ごとの文を、そのカードの中に出す。
  - 文は「起きたこと＋次にすること」（ADR-1071）。
  - ja・en の両方にキーを足す（ADR-027）。
- 追加は今の「＋ チャンネル追加」の Modal のまま（POST）。追加の Modal に「つながっている部屋なら Discord の名前もこの名前に変わります」と書く。
- `useRealtimeRefresh([TOPICS.notificationChannels], load)` で、合図が来たら一覧と room-status を読み直す（K8）。
  - 入力中のカードは上書きしない。保存していない変更があるカードは、そのまま残す。
- 権限の扱いは今のまま（manage かつ view で出す）。

## 4. 影響の範囲

- 送り先 API の呼び元は、この画面だけ。`frontend` を `notification-channels` で調べて、実装のときに全部を挙げる。
- 送り先の行を読む送り元5か所（recon §1）は webhook_url だけを使う。名前は使わない（実装のときに grep で確かめる）。
- 設計図の照合は、notice_rooms を渡す道（自社サーバーの確認・反映）だけ変わる。
- ゲートウェイの intent の追加で届く出来事は WEBHOOKS_UPDATE だけ。

## 5. 代替案

- 部屋の番号の列を足す: 番号の正本が DB と Discord に分かれ、Webhook を付け替えたときにずれる。migration も要る。採らない。
- 名前の正本を設計図に置いたまま: 会社ごとに変えられない（R1 に反する）。採らない。
- 定期的に全社を見回る: すぐにはそろわない（R4 に反する）。出来事で動く形を採る。見回りは起動時の1回だけ。
- 画面が数秒ごとに読み直す: 無駄が多く、ADR-1016 の合図の型と別の道になる。採らない。

## 6. リスクと対処

| リスク | 対処 |
|---|---|
| Webhook の応答に token が入っており、記録に漏れる | 応答の中身を記録・例外・戻り値に入れない。試験で、caplog に token の文字列が出ないことを確かめる |
| Discord が混んで保存が遅い | max_retries=1。429 はすぐ理由を返す |
| アプリで変えた直後に Discord の出来事が来て、同じ名前で読み直す | 同じ名前なら何もしない。合図は1回出るが、画面は同じ値を読むだけ |
| 設計図の「反映する」が名前を戻す | §3-6 で番号と名前を差し替える |
| 引けない Webhook の部屋が設計図で作り直される | 問題として止める（作らない） |
| 回数上限の数が不明 | 決め打ちしない。429 を理由として画面に出す |

## 7. 受け入れの条件

| 基準 | 検証方法 |
|---|---|
| K1: カードで名前を変えて保存すると、10秒以内に Discord の部屋の名前が同じになる | 本番で変えて Discord を見る（時刻つき○×）＋自動試験（rename_room が呼ばれ、Discord が返した名前が DB に入る） |
| K2: Discord で部屋の名前を変えると、10秒以内にアプリのカードの名前が同じになる | 本番で Discord で変え、開いたままのアプリを見る（○×）＋自動試験（resync_tenant が違う行だけを直し、合図を1回出す） |
| K3: カードで Webhook URL を別の部屋のものに変えて保存すると、カードの名前がその部屋の名前になり、試しの知らせがその部屋に届く | 自動試験（URL だけの変更で新しい部屋の名前が入る）＋本番で1回 |
| K4: 自社サーバーの「確認する」で、知らせの部屋の名前の差・作り直しが0件 | 自動試験（notice_rooms を渡すと rename・create が0件、None なら問題）＋本番の確認の結果 |
| K5: Bot の入っていないサーバーの部屋は、名前の欄が変えられず、理由が表示される | 自動試験（API 409 room_locked・画面で読むだけの欄と理由の文） |
| K6: 他の会社の送り先の名前は変わらない | 自動試験（会社を絞る WHERE）＋本番の読むだけの照会で前後の比較 |
| K7: Discord が名前を受け付けなかったとき、アプリの名前も変わらず、理由が表示される | 自動試験（400/403/429/5xx ごとの答え・DB 不変・画面の文） |
| K8: アプリの画面を開いたまま、ほかの人のアプリでの保存や Discord での変更が、読み直さずに10秒以内に見える | 自動試験（topic 照合の試験・画面が合図で読み直す）＋本番で Chrome を開いたまま確かめる |
| K9: token が記録に出ない | 自動試験（caplog）＋本番のゲートウェイの記録を token の形で数え0件 |
| K10: 型・試験・lint・CI が全部通る | CI の fail が0 |

- K8〜K10 は PO の質問（12/23）と安全のための本設計の追加。PO の承認は完了の報告で確かめる。

## 8. 外部・過去事例

- 過去事例（社内）
  - 予定の色・中身をアプリと Google で両方向にそろえた件（calendar-two-way-sync）。出来事で動き、同じ値なら書かない型で、行き来の繰り返しを0にした。
  - 合図で画面を読み直す型は ADR-1016（NoticeBell.tsx:151）。
- 外部事例: 数値つきの事例は使わない。Discord 公式の API 資料（Context7）だけを根拠にする。新しい方式の当たり外れではなく、公式の出来事と API をそのまま使う設計のため。

## 9. 維持の仕組み

- 名前の正本は notification_channels.channel_name。部屋は Webhook から引く。この2つは ADR-1095 に書く。
- Discord との話し口は notice_room_sync.py の1か所だけ。
- 合図は topics.py と topics.ts。試験が照合する。
- 守り手: `backend/tests/test_realtime_topics.py`・`backend/tests/test_notice_room_sync.py`・`frontend/src/pages/admin/DiscordWebhookChannelsSection.test.tsx`・`.github/workflows/design-token-guard.yml`・i18n の検査・Discord の画面を直すときの設計担当（Claude Opus）

## 10. 設計審査（Architect・同じ AI の自己審査）

- 判定: APPROVE（2026-12-23・Claude Opus）
- 根拠
  - 変える場所は recon の file:line で確かめた。
  - 表の形を変えず、正本を1か所に寄せる（DB の SSOT）。
  - 認可・会社の絞り込み・合図の道は今のものを使う。
  - 受け入れの条件は試験と本番の目視で○×が決まる。
- 未解決
  - Discord の回数上限の数（決め打ちしない設計で吸収）。
  - id1 の部屋がどのサーバーか（実装後の room-status で分かる。つながっていなければ K5 の形で表示）。
- クラウドでの別審査: 実装と同じ PR の中で、マージ前の審査役（opus）が設計と差分を照合する。
