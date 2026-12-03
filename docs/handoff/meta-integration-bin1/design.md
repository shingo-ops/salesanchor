# design: 段1・便1-A（WhatsApp の送受信とリアクション）

> この文書は何か（専門用語なしの1行）:
> WhatsApp で受ける・返す・写真・定型文・リアクションをアプリでできるようにするための、直す場所と確かめ方を並べた設計の下書き。

- 親（仕様書）: [../../specs/meta-integration/README.md](../../specs/meta-integration/README.md)・合格の見方 [../../specs/meta-integration/kgi.md](../../specs/meta-integration/kgi.md) の A1〜A6
- 現在地: [recon.md](./recon.md)（以下「recon §N」）
- 状態: **設計案 v2（審査 v1 の直しを反映・PO 判断待ち3件あり）**。設計審査 v1 は REVISE（[review-design-architect-v1.md](./review-design-architect-v1.md)・枝 `release/meta-integration-bin1-review1` 0c04b6eb9。同じ会社の AI どうしの審査）。PO 承認済みは「お客さんは BSUID で見分ける」（2026-12-03「1」）・「リアクションは今の仕組みを広げて1つ」（2026-12-02）・「差し込みのある定型文も送れる」（2026-12-04「1」）だけ。実装は未着手。
- 作成: 2026-12-03 Claude Opus（設計担当）
- 更新: 2026-12-04 審査 v1 の R1〜R9・L1〜L10 を反映（§9 に対応表）

## 0. 前提（PO の決定と守ること）

- 【PO 2026-12-02】推測で進めない。配線と DB の正本は1つ。データを分散させない。画面の部品はデザイントークンと金型に従い、金型にないハードコードは作らない。分からないことは聞く。
- 【PO 2026-12-03「1」】WhatsApp のお客さんは BSUID で見分ける。電話番号は届いたときだけ一緒に記録する。ADR-098 の WhatsApp の1行を直す。
- 【PO 2026-12-02】リアクションは今の受信箱の仕組み（Discord 用）を広げる。見た目と記録の置き場は1つ。受けたリアクションは文の下に小さく絵文字で出す。
- 実装を始めるのは Messenger/Instagram の審査が通った後（kgi.md 運用方針）。
- A5（ほかの会社）はこの便に入れない。自社の番号で A1〜A4・A6 を作る（kgi.md 送り事項2・recon §6）。

## 1. 関わる ADR

| ADR | この設計での扱い |
|---|---|
| ADR-098 | WhatsApp の行を「BSUID（主）・電話番号（届いたときだけ・従）」に直す改訂が要る（recon §3・§9 の1）。改訂の文案は便1-A-0 で出す |
| ADR-095 | 会話の正本は `meta_messages` 1つ。WhatsApp も同じ表に入れる（recon §2） |
| ADR-135・ADR-136（`docs/adr/ADR-136-cc-bot-github-identity.md` ではなく GO 手順を定めた側。CLAUDE.md「危険PRのGO手順」） | DB を変える便は危険 PR。PO の「GO #番号」まで main に入れない |
| ADR-027 | 画面の文字はすべて `t("key")`。ja/en 同じキー |
| ADR-144 | 新しい部品は作らず `components/` の金型を使う（Select・既存のリアクション表示） |
| ADR-025 | 鍵（`*_token_encrypted`）を DB に手で入れない。画面から入れる道を作る |
| ADR-024・ADR-041 | Meta 連携の作り・許可の記録（granted_scopes）の流儀に合わせる |

## 2. 直し方（recon §9 の 12 件ごと）

### 2-1. お客さんの見分け方（§9 の1）
- `lead_channels` に `platform='whatsapp'`・`external_id=<BSUID>` で1行。表は変えない（`backend/app/services/tenant.py:1076`〜`:1085`・255 文字まで）。
- 電話番号の置き場は **PO 判断待ち（§7 の3）**。【事実】候補だった `customer_contact_channels` は廃止済み（`backend/app/services/tenant.py:2567`「テーブル廃止」）。残る候補は ①担当者に付く `contact_contact_channels`（`backend/app/services/tenant.py:333`・読み手 `backend/app/routers/contact_channel_links.py:144`）、②リードの `leads.whatsapp_link`（`migrations/095_add_lead_social_links.sql:26`。画面からは ADR-108 で外した `frontend/src/pages/inbox/InboxProfileModal.tsx:114`）。【事実】受信の道（`backend/app/routers/webhook.py`）は担当者（contacts）を作らない（`git grep contact_id` で該当なし）ので、①は受けた時点では入れ先が無い。決まるまで、電話番号は `meta_messages.raw_payload` に残るだけで別の欄には写さない。
- お客さんが電話番号を変えると BSUID が作り直される。`system` の知らせ（`user_changed_number` / `user_changed_user_id`）を受けたら、`lead_channels.external_id` を `previous_user_id` から新しい値へ1行書き換える（recon §3）。古い値の行を残さない（正本を1つに保つ）。
- 書き換え先の値の行がすでにある時（`UNIQUE (platform, external_id)`・`backend/app/services/tenant.py:1084`。新しい BSUID の文が先に届いて別のリードができた場合）の扱いは **PO 判断待ち（§7 の4）**。決まるまでは書き換えずに失敗を記録し、Discord の知らせで担当に伝える（黙って片方を消さない）。
- ADR-098 の WhatsApp 行の改訂を便1-A-0（書類だけ）で出す。改訂文に「BSUID だけの相手はリンク（`wa.me/<番号>`）を作れない」ことを書く（ADR-098 `:53`「IDが真実、リンクは導出」の WhatsApp 部分が電話番号前提のため）。

### 2-2. 会話の表の欄の長さ（§9 の10）
- `meta_messages.sender_id`・`recipient_id` を `VARCHAR(255)` に広げる（全テナント。`lead_channels.external_id` と同じ長さにそろえる）。本番の今の長さは 100（tenant_006 の recipient_id だけ上限なし。recon §3）。広げるだけなので、今のデータは変わらない。
- 新しい会社の作り（`backend/app/services/tenant.py:1045` 付近）も同じ長さに直す。
- 型を広げるのは `backend/AGENTS.md:28`「カラム削除・リネーム・型変更は要PO確認」に当たる。**PO 確認待ち（§7 の5）**。

### 2-3. 接続の情報の置き場（§9 の4・7）
- 今の `tenant_meta_config` は Page 用で、`page_id`・`page_name`・`page_access_token_encrypted` が必須（`migrations/040_create_tenant_meta_config.sql:26`〜`:28`）。WhatsApp の番号は Page と別のものなので、同じ行に入れると必須の欄が埋まらない。
- 各会社に `tenant_whatsapp_config` を1つ作る。欄: `phone_number_id`・`waba_id`・`display_phone_number`・`access_token_encrypted`（BYTEA・今と同じ Fernet）・`is_active`・`connected_by_staff_id`・`connected_at`・`granted_scopes`。重複不可は「有効な phone_number_id は1つ」。RLS は 040 と同じ形。
- 知らせの振り分けは今の `public.meta_page_routing` 1つに寄せる（振り分けの表を2つにしない）。`tenant_meta_config.id` と `tenant_whatsapp_config.id` は別の連番で同じ値になりうるため、`config_kind` を足して主キーを `(tenant_id, config_kind, config_id)` にする。
- 【審査 v1 Q1 の事実】主キーに依存するのは書き手だけ: `migrations/044_create_meta_page_routing_trigger.sql:44`〜`:48`（DELETE が `config_kind` で絞らない）・`:64`（`ON CONFLICT (tenant_id, config_id)`）と、新しい会社用の写し `backend/app/services/tenant.py:2783`〜`:2825`（`:2791`〜`:2793`・`:2810`）。主キーだけ先に変えると ON CONFLICT が合う重複不可を失い、`tenant_meta_config` への書き込み（Page の接続・鍵の更新・切断）が全部失敗する。読み手 `backend/app/routers/webhook.py:86`〜`:99`・`:192`〜`:200` は主キーを使わない。
- 手順（1つの取引で流す）: ①`config_kind VARCHAR(16) NOT NULL DEFAULT 'page'` を足す ②主キーを付け替える ③Page 用の同期関数（044 と `tenant.py` の写しの両方）を、DELETE を `config_kind='page'` でも絞り ON CONFLICT を新しい主キーにした形へ作り直す ④WhatsApp 用の同期関数を `config_kind='whatsapp'` 固定で別に作り `tenant_whatsapp_config` に付ける。
- ③④の SQL は `INSERT INTO public.meta_page_routing`・`DELETE FROM public.meta_page_routing` を含むため、`migrations/*.sql` に書くと migration-guard 確認7（`scripts/check-migration-value-writes.py:158`〜`:161`・例外一覧なし）で止まる（コードを読んだ結果・実走は未確認）。044 と同じく `scripts/migrate_meta_page_routing.py` 系の Python から流す（`migrations/044_create_meta_page_routing_trigger.sql:2` の型紙）。便1-A-1 の作業カードで、確認7 の実走（試しの PR で止まるか）を最初の手順にする。
- 列と制約: `whatsapp_phone_number_id VARCHAR(64)`（NULL 可）。CHECK `config_kind IN ('page','whatsapp')`、CHECK `(config_kind <> 'page' OR page_id IS NOT NULL)`、CHECK `(config_kind <> 'whatsapp' OR whatsapp_phone_number_id IS NOT NULL)`。`whatsapp_phone_number_id` に**会社をまたいだ**重複不可（`WHERE is_active` の部分索引）を付ける（読み手が `ORDER BY tenant_id LIMIT 1`＝`webhook.py:96`〜`:98` なので、2社が同じ番号を入れると黙って片方へ入るのを防ぐ）。`page_id` が今 NOT NULL なら NULL 可へ緩める（WhatsApp 行に page_id は無い）。※`page_id` の今の NULL 可否は便1-A-1 カードで `migrations/043_create_meta_page_routing.sql` を開いて確かめる。
- 読み手 `backend/app/routers/webhook.py:86` の許可の集合に `whatsapp_phone_number_id` を足す。
- 試し用の種 `scripts/qa/seed-tenant.sql:222`〜`:225` は `config_kind` を指定しないので既定値 `'page'` で動く。`backend/app/ops/tenant_rls_allowlist.py:42`〜`:45` の理由文に「WhatsApp の番号でも引く」を足す。
- AI の読むだけの道の一覧（`migrations/20261024_100300_create_ai_cloud_views.sql:629` の形）に新しい表と `meta_page_routing` の新しい列を足し、鍵の欄は隠す（`access_token_encrypted` は `migrations/20261024_100000_create_ai_cloud_meta.sql:76` の `_encrypted$` で自動で外れる）。
- 自社の番号の鍵は、Meta の管理画面で作る「システムユーザーの鍵」を、super admin だけが開ける画面から入れて暗号化して保存する（ADR-025：手で DB に入れない）。入れた・変えた・外した操作は ADR-025 の監査記録（audit_log）に残す。画面は既存の入力の金型を使う。
- 許可の一覧（`backend/app/routers/meta_inbox.py:62`〜`:70`）は Page 用のまま。WhatsApp の鍵は上の画面で入れるので、この便では足さない（A5 の Embedded Signup は便1-A の後）。

### 2-4. 受信（§9 の5・6）
- 入口は今の `POST /webhook/messenger` 1本のまま。署名検証も同じ（`backend/app/routers/webhook.py:278`）。`object == "whatsapp_business_account"` の分岐を `:862` に足す。
- 会社は `entry[].changes[].value.metadata.phone_number_id` で `meta_page_routing` から引く。
- `messages[]` の種類ごと: `text`→本文、`image`→2-6、`reaction`→2-7、`system`→2-1 の付け替え。それ以外の種類は捨てずに1行残す。DB には本文を空にし、`attachment_type` に `unsupported:<type>`（例 `unsupported:video`）を入れ、元の知らせは `raw_payload` に残す。日本語・英語の文は DB に書かない。画面が `attachment_type` を見て `t("inbox.whatsapp.unsupportedType")` で出す（ADR-027）。※`attachment_type` の長さに `unsupported:` ＋種類名が収まるかは便1-A-2 カードで欄の定義を開いて確かめ、収まらなければ便1-A-1 に戻す。
- `statuses[]`（送った・届いた・読んだ・失敗）は、この便では失敗だけを記録する。【事実】欄は既にある: `meta_messages.error_code VARCHAR(50)`・`error_message TEXT`（`migrations/041_extend_meta_messages.sql:43`〜`:44`、新しい会社は `backend/app/services/tenant.py:1516`〜`:1517`）。画面も既にこの欄で失敗を出す（`frontend/src/pages/inbox/InboxMessageThread.tsx:565` `failed = !!msg.error_code`）。`statuses[].id` を `message_id` として `direction='outbound'` の行を引き、`error_code`・`error_message` を書く。`status` 列（`migrations/20260622_010000_add_meta_messages_master_history_columns.sql:38`）は読み手が無く意味が決まっていないので使わない。
- 保存は `_persist_meta_message`（`:601`）の platform の許可に `whatsapp` を足す（`:623`・`:557`）。リードの作成と `lead_channels` の書き込みは Messenger と同じ道（`:586`・`:683`・`:712`）を通す。
- 保存の後の処理（`:962` 以降）: 画面の即時更新・翻訳・担当への知らせは同じものを通す。プロフィール画像の取得は WhatsApp では取れないので飛ばす。Discord の知らせの題に WhatsApp の分岐を足す（`:995`〜`:998`）。

### 2-5. 送信（§9 の3・6）
- 入口は今の `POST /leads/{lead_id}/messages`（`backend/app/routers/leads.py:1805`）のまま。platform の許可に `whatsapp` を足す（`:1903`）。
- 送り先は、WhatsApp では正本の `lead_channels.external_id`（`platform='whatsapp'`）から取る。今の Messenger/IG の「最後に受けた文の `sender_id`」（`backend/app/routers/leads.py:1874`〜`:1882`・`:1935`）は使わない（BSUID の付け替え後、新しい値の文が来るまで古い BSUID に送ってしまうため）。Messenger/IG の取り方は変えない。Graph へは `recipient` で送る（recon §3）。`to` は使わない（両方入れると `to` が勝つため）。
- `backend/app/services/meta_graph.py` に WhatsApp の送信関数を1つ足す（文・写真・定型文・リアクションの4種類を `type` で分ける）。宛先は `/<phone_number_id>/messages`。
- 送れる期間: `backend/app/services/messaging_window.py` に platform を引数で渡す。WhatsApp は「24時間以内＝普通の文も定型文も可」「24時間超＝定型文だけ可」「一度も受けていない（`lead_channels` に whatsapp の行が無い）＝送り先が無いので送れない」。7日の札は使わない。返す値に `can_send_template` を足し、今の3つの値の意味は変えない（Messenger/IG の動きを変えない）。
- 画面: `frontend/src/pages/inbox/useInboxState.ts:825` の `canSend` は普通の文だけの判定のまま。WhatsApp で `can_send_at_all=false` かつ `can_send_template=true` のとき、入力欄の代わりに定型文の欄（2-8）を出す。サーバー側でも同じ判定で 400 を返す（画面だけで止めない）。

### 2-6. 写真（§9 の9・11）
- 受信: 知らせの `image.id` で `GET /<id>` を引き、5分以内に鍵つきで取り込み、Discord と同じ `lead_attachments` に保存して配る道を `attachment_url` に入れる（recon §8-2・§4-2）。id は7日で失効するので、受けたその場で取り込む。
- 保存関数（`backend/app/discord_gateway/ticket_channel_writer.py:45`）を「鍵を付けて取りに行ける」形に広げ、置き場所を Discord 専用の所から共通の所（`backend/app/services/` 配下）へ移す。保存の道は1つにする。
- ファイル名はメッセージ番号を使わず、`lead_attachments.id` か、メッセージ番号の sha256 先頭で作る（recon §8-2：`/`・`+` が入るか未確認のため）。
- `lead_attachments.message_id` を `TEXT` に広げる（`meta_messages.message_id` と同じ。recon §8-2）。型変更なので **PO 確認待ち（§7 の5）**。重複不可（`migrations/20260902_100000_create_lead_attachments.sql:85`）は型を変えても残る。
- 送信: 今の `POST /leads/{lead_id}/messages/image`（`backend/app/routers/leads.py:2450`）に WhatsApp の分岐を足す。WhatsApp は JPEG/PNG/WebP・5MB までに絞る（recon §4-2）。`/<phone_number_id>/media` に上げて id で送る。送った写真は Discord と同じく `lead_attachments` に保存して配る（`:2629`〜`:2697` と同じ形）。
- 画面の写真の選び方は今のまま。WhatsApp で受け付けない形・大きさは、選んだ時に画面で止めて理由を出す（文言は i18n キー）。

### 2-7. リアクション（§9 の2・12）
- 表 `meta_message_reactions` の送り手の列 `reactor_discord_user_id` は**名前を変えない**（審査 v1 R2 案A）。意味を「その道での送り手の id」に広げ、列の COMMENT と新しい ADR（便1-A-0）に書く。【理由・事実】反映は「コードの入れ替え→DB の変更」の順（`.github/workflows/deploy.yml:540`・`:567` の後に `:1168`〜`:1186`）で、名前を変えると DB の変更が終わるまで Discord のリアクションが記録されず、画面からも消えて見える（`backend/app/routers/leads.py:1134`〜`:1140` が誤りを握りつぶす）。名前を変えなければ DB 変更が要らず止まりも無い。道は親の `meta_messages.platform` で分かるので、列は足さない（同じ値を2か所に持たない）。
- 書き手を共通の関数1つにまとめる（今の `backend/app/discord_gateway/reaction_writer.py:130`〜`:147` を移す）。Discord のゲートウェイも WhatsApp もこの関数を呼ぶ。この関数は `set_tenant_context` を通す（表の `tenant_id` の既定値と RLS が `app.tenant_id` を使う。`migrations/20260927_100000_create_meta_message_reactions.sql:47`・`:87`〜`:88`）。
- 重複の防ぎ方（WhatsApp）: 重複不可 `(meta_message_id, emoji_name, emoji_id, reactor_…)`（同 `:57`〜`:58`）の `emoji_id` は NULL 可で、PostgreSQL は NULL どうしを別物と数えるため、普通の絵文字（WhatsApp は全部これ）では `ON CONFLICT … DO NOTHING`（`reaction_writer.py:137`）が効かない。WhatsApp の書き込みは、1つの取引の中で ①親の `meta_messages` の行を `SELECT … FOR UPDATE` で押さえる ②同じ文・同じ送り手の行を消す ③入れる、の順で行う（制約は変えない）。Discord の今の書き方は変えない（Discord の普通の絵文字で同じ穴があるのは今からある問題で、この便の範囲外。別件として記録する）。
- お客さんからのリアクション: `reaction.message_id` で `meta_messages` を引き、上の手順で1行にする（WhatsApp は1人1つ）。`emoji` が無い知らせは「外した」なので①②だけ行う。
- こちらからのリアクション: WhatsApp は写しが返らないので、Meta が受け付けた（返事に番号がある）時点でアプリが `is_bot_reaction=TRUE`・`reactor_discord_user_id=<phone_number_id>` で、上と同じ手順で書く。
- 押す入口: 今の `backend/app/routers/discord_reactions.py:121`（POST）は Discord の API だけを呼ぶ。道に依らない入口に広げる（パスは今の `frontend/src/pages/inbox/reactionPaths.ts:3` のまま使える形）。
- 画面: `frontend/src/pages/inbox/InboxMessageThread.tsx:568` の `canReact` に `whatsapp` を足す。ただし相手の文だけ・30日以内だけ（error 131009 の決まり。recon §4-2）。押せる絵文字は今の一覧（`frontend/src/pages/inbox/reactionEmojiPresets.ts:2`）を使う。
- 外す操作: WhatsApp で外す方法は公式に書かれていない（recon §4-2・未確認）。**この便では WhatsApp の文には外すを出さない**。自社の番号での実地の試しで外し方が確かめられたら、別の小さな便で足す。

### 2-8. 定型文（§9 の8）
- 一覧は Meta から毎回読む（`GET /<waba_id>/message_templates?status=approved`）。アプリに写しを持たない（データを分散させない・承認の取り消しもすぐ反映される）。
- 選ぶ欄は `frontend/src/components/Select.tsx` の金型（recon §8）。表示は「名前（言語）」。
- 【PO 2026-12-04「1」】差し込み（`{{1}}`・`{{name}}`）がある定型文も選べるようにする。送る前に空欄を埋める欄を出す。
- 空欄の数と名前は、一覧の `components[].type=BODY` の `text` と `example`（`body_text` か `body_text_named_params`）から読む（公式 Template management）。`parameter_format` が `POSITIONAL` なら `{{1}}` 順、`NAMED` なら名前で並べる。
- 空欄の入力は `frontend/src/components/TextField.tsx` の金型を使う。新しい部品は作らない。空欄が1つでも空なら送るボタンを押せない。サーバー側でも空欄の数が合わなければ 400 を返す。
- 一覧に出す線引き: 出すのは「本文（BODY）の差し込みだけ」の定型文と、見出しが差し込みの無い文字だけの定型文。出さないのは、見出しが写真・動画・書類のもの、見出しの文字に差し込みがあるもの、ボタンに差し込みがあるもの（埋める欄の形が本文と違い、この便では作らないため）。出さない定型文があるときは、一覧の下に件数と理由を1行で出す（`t()`）。
- 【審査 v1 Q3】A4 の○×は定型文の形を問わない（`docs/specs/meta-integration/kgi.md:23`）。A4 の前提として「本文だけの承認済み定型文が1つ以上ある」ことを受入条件（§4）と未決（§7 の2）に書く。
- 送信は `type: "template"`・`template: {name, language: {code}, components: [{type: "body", parameters: [{type: "text", text}]}]}`。`NAMED` のときは各値に `parameter_name` を付ける（順不同）。`POSITIONAL` のときは文の中の順番どおりに並べる（公式 Template fundamentals・2026-12-04 確認）。宛先は本文の他の送信と同じく `recipient`（BSUID）。部品の誤りは error 132018。
- 送れるのは `status=APPROVED` だけ（同上）。一覧を毎回読むので、取り消された定型文は次に開いた時から出ない。
- 送った定型文は `meta_messages` に、本文を差し込み後の文で1行入れる（会話の置き場は1つ）。

## 3. 便の分け方（1回の本番反映に1つのテーマ）

| 便 | 中身 | DB | 危険 PR |
|---|---|---|---|
| 1-A-0 | ADR-098 の改訂・新しい ADR（WhatsApp の接続と送れる期間の決まり） | なし | いいえ（書類だけ） |
| 1-A-1 | DB: 2-2 の欄広げ・2-3 の表と振り分け（主キー付け替えと同期関数の作り直しを1つの取引で）・2-6 の欄広げ・2-7 の列の COMMENT | あり | はい（PO「GO #番号」） |
| 1-A-2 | 受信（文・写真・system・リアクション受け・失敗の記録）と接続の画面 | なし | いいえ |
| 1-A-3 | 送信（文・写真）と送れる期間・定型文 | なし | いいえ |
| 1-A-4 | リアクション送り | なし | いいえ |

- 反映の順は「コードの入れ替え→DB の変更」（`.github/workflows/deploy.yml:540`・`:567`→`:1168`〜`:1186`）。1-A-1 は DB だけを変え、今のコードが読み書きする列の名前を変えない。欄を広げるのと列・表・CHECK を足すのは今のコードの動きを変えない。新しい列を使うコードは 1-A-2 以降なので、1-A-1 が本番に入った後に出す。
- 新しい migration の登録先は、便1-A-1 カードで `.github/workflows/deploy.yml:277` と `scripts/run_all_migrations.sh` を開いて決める（`backend/AGENTS.md:34` は deploy.yml と書き、deploy.yml:277 は run_all_migrations.sh と書いているため）。

## 4. 受入条件と確かめ方

| 基準 | 検証方法 |
|---|---|
| A1: 10通が10通とも1分以内に受信箱に出る | 自社の番号へ試しのスマホから10通。各通の送った時刻と画面に出た時刻を表にし、10/10 で○ |
| A2: 10通返して10通届き失敗0 | 受信箱から10通。相手のスマホの画面で10/10、`meta_messages` の送った行10件・失敗の記録0件で○ |
| A3: 写真の受け・返しが両方の画面に出る | 受け1枚・返し1枚。受信箱と相手のスマホの両方に出て、`lead_attachments` に2行で○ |
| A4: 24時間過ぎは普通の文が画面で止まり、定型文は届く | 前提: 本文だけの承認済み定型文が1つ以上ある。最後の受信から24時間を過ぎた相手で、普通の文の入力欄が出ない・API に直接送っても 400、定型文1通が相手のスマホに届けば○ |
| A6: 3通にリアクションを付け3つとも相手のその文に出る | 相手の文3通に付け、相手のスマホの画面で3/3 で○ |
| 受けたリアクションが文の下に出る（送り事項4） | 相手から3通に付けてもらい、受信箱の3通の下に出れば○。外したら消えれば○ |
| BSUID の付け替え | 試しで電話番号を変えるのは難しいため、自動の試験で system の知らせを流し、`lead_channels` の行が1行のまま新しい値になれば○ |
| 欄の長さ | 本物の PostgreSQL の試験で 131 文字の BSUID を `meta_messages`・`lead_channels` に書けて○ |
| 振り分けの表の主キー付け替え後も Page の書き込みが通る | 本物の PostgreSQL の試験で、付け替え後に `tenant_meta_config` へ接続・鍵の更新・切断の3つを流し、3つとも成功し `meta_page_routing` の page 行が1行のままで○ |
| 同じ番号を2社に入れられない | 本物の PostgreSQL の試験で、2社目の `tenant_whatsapp_config` に同じ有効な番号を入れると失敗して○ |
| 同じリアクションの知らせが2回来ても1行 | 自動の試験で同じ reaction の知らせを2回流し、`meta_message_reactions` の行が1行で○ |
| 送った文の失敗が画面に出る | 自動の試験で `statuses` の failed を流し、送った行の `error_code` が埋まり、画面の試験でその文が失敗の表示になって○ |
| 定型文の空欄の数が合わないと送れない | 自動の試験で空欄の数を変えて送り 400 で○ |
| WhatsApp で受け付けない写真が止まる | GIF と 5MB 超の写真を、画面の試験で選んだ時に止まり、API に直接送っても 400 で○ |
| 未対応の種類の知らせも1行残る | 自動の試験で video の知らせを流し、`meta_messages` に1行（`attachment_type='unsupported:video'`）で、画面に ja/en の文が出て○ |
| 反映中に Discord のリアクションが止まらない | 便1-A-1 は今のコードが使う列の名前を変えない（DB の差分に `RENAME COLUMN` が0件）で○。反映後すぐ Discord で1回付けて画面に出れば○ |
| Messenger/IG/Discord を壊さない | 今の試験が全部緑。本番で Discord のリアクション1回・Messenger の返信1回が今までどおりで○ |
| 画面の決まり | `ui-governance-gate` と `e2e.yml` の画面の試験（vitest・`.github/workflows/e2e.yml:89`）が緑、ja/en のキーが同数で○ |

## 5. 外部・過去事例

- 公式資料（Meta for Developers・2026-12-02〜03 取得。抜き書きは Mac の `/tmp/CC報告ファイル/meta-bin1a-recon/`）: 識別は BSUID、受けた写真の id は7日・URL は5分で失効、リアクションは「送った」の知らせだけ、定型文の一覧は WABA から取る。この設計の 2-1・2-6・2-7・2-8 はこれに直接従っている。
- 過去の自社の事例: Discord の写真を受けた時に保存する作り（attachment-storage 便4・便6）。URL の期限切れで写真が消えた経験から作った道で、WhatsApp の URL 5分の決まりにそのまま使える。
- 他社の数値つき導入事例は使わない。理由: この便の成否は Meta の決まりに合うかで決まり、他社の数値はその証明にならないため。

## 6. 弊害・危ない所と対処

| 危ない所 | 対処 |
|---|---|
| 列名変えで Discord のリアクションが止まる | 列名を変えない（2-7）。COMMENT と ADR で意味を広げる |
| 振り分けの表の主キー変更で Page の書き込みと Messenger の受信が止まる | 主キー付け替えと同期関数の作り直しを1つの取引で流す（2-3）。本物の PostgreSQL の試験で接続・鍵の更新・切断を流す（§4） |
| 同期関数の作り直しが migration-guard 確認7 で止まる | 044 と同じく Python から流す。便1-A-1 カードの最初に試しの PR で確かめる |
| WhatsApp の鍵の期限・取り消し | システムユーザーの鍵は期限なしを選べるが、取り消されたら送信が 401 になる。失敗を画面に「接続し直してください」と出す |
| 受けた写真の取り込みの失敗 | 失敗しても文の行は残す。DB には失敗の印だけを残し、画面が `t()` で「取り込めませんでした」と出す（Discord と同じ扱い・ADR-027） |

## 7. 未決（PO に1件ずつ聞く）

1. （決定済み 2026-12-04「1」）定型文の差し込みは、空欄を埋める欄を出して送れるようにする。
2. 新しい WhatsApp 番号を Meta に登録済みか。あわせて、本文だけの承認済み定型文が1つ以上あるか（A4 の前提）。【事実 2026-12-04】アプリ「Sales Anchor」（1250869697105619）には WhatsApp の使い道（WHATSAPP_BUSINESS_MESSAGING・必須の許可 whatsapp_business_messaging / whatsapp_business_management）が設定済み（Meta 開発者ツールの list_configured）。【未確認】番号そのものが登録済みかは、この道具では見えない。実装カードを出す前に WhatsApp Manager の画面で確かめる（PO に画面を見てもらうか、WhatsApp Business Tools の接続を足す）。

3. **（PO 判断待ち）WhatsApp の電話番号をどこに記録するか**（2-1）。①担当者の連絡手段（`contact_contact_channels`。受けた時点では担当者が無い）②リードの WhatsApp 欄（`leads.whatsapp_link`。画面からは外してある）③別の欄に写さず、会話の元の記録（`raw_payload`）にだけ残す。
4. **（PO 判断待ち）BSUID の付け替え先に別のリードが既にある時どうするか**（2-1）。決まるまでは書き換えずに担当へ知らせる。
5. **（PO 確認待ち）欄を広げる型変更2件**（`backend/AGENTS.md:28`）: 会話の表の送り手・送り先の欄を 100→255 文字（2-2）、写真の表のメッセージ番号を文字数の上限なしへ（2-6）。どちらも広げるだけで今のデータは変わらない。

## 8. 設計審査

- v1（2026-12-03・クラウドの Claude Opus・同じ会社の AI どうしの審査）: **REVISE**。結果は [review-design-architect-v1.md](./review-design-architect-v1.md)（枝 `release/meta-integration-bin1-review1` 0c04b6eb9）。
- v1 の直しは §9 の表のとおり反映した。§7 の3〜5 が決まった後、v2 の審査に出す。

## 9. 審査 v1 の直しの対応

| 指摘 | 反映した所 |
|---|---|
| R1 主キー付け替えの手順 | 2-3（1つの取引・Python から流す・読み手の許可の集合） |
| R2 列名変えの止まり | 2-7（案A: 名前を変えない）・§3・§6。型変更の PO 確認は §7 の5 |
| R3 振り分けの表の CHECK と会社をまたいだ重複不可 | 2-3 |
| R4 電話番号の置き場 | 2-1・§7 の3（PO 判断待ち） |
| R5 付け替えの衝突と送り先 | 衝突は 2-1・§7 の4（PO 判断待ち）。送り先は 2-5（`lead_channels` から取る） |
| R6 リアクションの重複 | 2-7（親の行を押さえて消す→入れる・制約は変えない） |
| R7 失敗の欄・定型文の線引き・A4 の前提 | 2-4・2-8・§4・§7 の2 |
| R8 受入条件の追加 (a)〜(h) | §4 に8行足した |
| R9 未対応の種類の文を DB に書かない | 2-4・§6 |
| L1 要確認の件数 | §8 を書き直した |
| L2 更新日 | 冒頭に更新の行 |
| L3 ADR-136 が2本 | §1 |
| L4 `set_tenant_context` | 2-7 |
| L5 「受信なし」の書き分け | 2-5 |
| L6 migration の登録先 | §3 |
| L7 画面の試験の名前 | §4 |
| L8 AI の読む道の分類 | 2-3（列名を変えないので `reactor_` の古い名前の件は無くなる） |
| L9 BSUID だけの相手のリンク | 2-1 |
| L10 監査記録 | 2-3 |

## 維持の仕組み

- 守り手: `.github/workflows/migration-guard.yml`（便1-A-1 の DB 変更を危険 PR として止める）・`.github/workflows/ui-governance-gate.yml`（金型外の部品・色の直書きを止める）・`.github/workflows/test.yml`（WhatsApp の受信・送信・リアクション・欄の長さの試験を毎回流す）
- 対象: WhatsApp の知らせが捨てられること、24時間過ぎに普通の文が送れてしまうこと、リアクションの置き場が2つに分かれること、BSUID が欄に入らず保存に失敗すること。
